import json
import tempfile
from datetime import date
from pathlib import Path
from unittest import expectedFailure, mock

from django.contrib.gis.geos import MultiPolygon, Point, Polygon
from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.test import TestCase

from core.models import Boundary, ExternalIdentifier, Person
from core.tests import init_boundary

from .districts import ImportProblem, load_chamber, load_districts
from .models import (
    GoverningBody,
    Legislation,
    LegislationTracker,
    LegislativeCommittee,
    LegislativeSession,
    MemberVote,
    PoliticalParty,
    PoliticalSubdivision,
    PublicOffice,
    PublicOfficial,
    PublicOfficialPosition,
    RecordedVote,
    SubdivisionBoundary,
)
from .utils import get_first_monday_of_year


class UtilsTests(TestCase):

    def test_first_monday_of_year(self):
        self.assertEqual(get_first_monday_of_year(2025), date(2025, 1, 6))

    def test_first_monday_when_year_starts_on_monday(self):
        self.assertEqual(get_first_monday_of_year(2024), date(2024, 1, 1))


class GoverningBodyTests(TestCase):

    def test_create_governing_body(self):
        governing_body = init_governing_body()
        self.assertIsInstance(governing_body, GoverningBody)
        self.assertEqual(governing_body.boundary.name, 'Pennsylvania')


class PoliticalSubdivisionTests(TestCase):

    def test_political_subdivision_creation(self):
        political_subdivision = init_political_subdivision()
        self.assertEqual(political_subdivision.seats, 1)
        self.assertEqual(political_subdivision.governing_body().name, 'Pennsylvania State Government')

    # The app doesn't enforce PoliticalSubdivision.seats yet: nothing stops a
    # one-seat district from having two officials in it. Remove
    # expectedFailure once a check is added.
    @expectedFailure
    def test_seat_assignments(self):
        """
        Ensure the number of officials is not larger than a subdivision's number of seats.
        """
        political_subdivision = init_political_subdivision()
        init_position(political_subdivision, init_public_official('Jane', 'Doe'))
        extra = PublicOfficialPosition(
            name='State Senator',
            political_subdivision=political_subdivision,
            public_official=init_public_official('John', 'Roe'),
        )
        with self.assertRaises(ValidationError):
            extra.full_clean()


class PublicOfficialPositionTests(TestCase):

    def test_public_official_position_creation(self):
        political_subdivision = init_political_subdivision()
        position = init_position(political_subdivision, init_public_official())
        self.assertEqual(position.type, PublicOfficialPosition.Type.LEGISLATIVE)
        self.assertEqual(position.political_subdivision, political_subdivision)
        self.assertEqual(position.public_office, political_subdivision.public_office)


class PublicOfficialTests(TestCase):

    def test_public_official_creation(self):
        official = init_public_official()
        self.assertEqual(official.full_name(), 'Jane Doe')
        self.assertEqual(official.political_party.name, 'Peace Party')

    def test_position_assignment(self):
        political_subdivision = init_political_subdivision()
        official = init_public_official()
        position = init_position(political_subdivision, official)
        official.position = position
        official.save()
        official.refresh_from_db()

        self.assertEqual(official.position.political_subdivision, political_subdivision)
        self.assertTrue(official.is_elected())


class LegislationTrackerTests(TestCase):

    def test_tracker_creation(self):
        legislation = Legislation.objects.create(title='An Act for Testing', number='1')
        tracker = LegislationTracker.objects.create(name='Test Tracker', legislation=legislation)
        self.assertEqual(tracker.legislation, legislation)


class CongressTests(TestCase):
    """Made-up votes shaped like the ones the House and Senate publish."""

    @classmethod
    def setUpTestData(cls):
        cls.congress = GoverningBody.objects.create(
            name='United States Congress',
            level=GoverningBody.Level.FEDERAL,
            boundary=Boundary.objects.create(name='United States', level='nation'),
        )
        cls.house = PublicOffice.objects.create(
            name='US House', governing_body=cls.congress, bill_prefix='H.R.',
            concurrent_resolution_prefix='H.Con.Res.', total_seats=435,
        )
        cls.senate = PublicOffice.objects.create(
            name='US Senate', governing_body=cls.congress, bill_prefix='S.', total_seats=100,
        )
        cls.session = LegislativeSession.objects.create(
            name='119th Congress', session_id='119', governing_body=cls.congress,
        )
        cls.bill = Legislation.objects.create(
            legislative_session=cls.session, public_office=cls.house,
            type=Legislation.Type.BILL, number='1', title='An Act for Testing',
            status=Legislation.Status.PASSED_ONE_CHAMBER,
        )
        cls.official = init_public_official()
        ExternalIdentifier.objects.create(
            content_object=cls.official.person, scheme=ExternalIdentifier.BIOGUIDE, value='D000000',
        )

    def init_vote(self, **kwargs):
        defaults = {
            'legislative_session': self.session,
            'public_office': self.house,
            'number': 10,
            'held_on': date(2025, 3, 4),
            'question': 'On Passage',
        }
        return RecordedVote.objects.create(**defaults | kwargs)

    def test_house_vote_round_trip(self):
        vote = self.init_vote(
            legislation=self.bill, category=RecordedVote.Category.PASSAGE, result='Passed',
            yes_count=1, not_voting_count=1, source_url='https://clerk.house.gov/Votes/202510',
        )
        person = ExternalIdentifier.objects.find(Person, ExternalIdentifier.BIOGUIDE, 'D000000')
        MemberVote.objects.create(
            recorded_vote=vote, public_official=person.publicofficial_set.get(),
            recorded_party='D', position=MemberVote.Position.YES, recorded_position='Aye',
        )
        self.assertFalse(vote.totals_match())
        MemberVote.objects.create(
            recorded_vote=vote, public_official=init_public_official('John', 'Roe'),
            recorded_party='R', position=MemberVote.Position.NOT_VOTING, recorded_position='Not Voting',
        )

        vote = RecordedVote.objects.get(number=10, public_office=self.house)
        self.assertEqual(vote.legislation, self.bill)
        self.assertEqual(vote.question, 'On Passage')
        self.assertTrue(vote.totals_match())
        self.assertEqual(self.official.member_votes.get().recorded_position, 'Aye')

    def test_senate_vote_round_trip(self):
        """A nomination decided by the Vice President: no bill, and a tie-breaker."""
        vote = self.init_vote(
            public_office=self.senate, question='On the Nomination', result='Nomination Confirmed',
            category=RecordedVote.Category.NOMINATION, required_majority='1/2', yes_count=1, no_count=1,
            tie_breaker_by='Vice President', tie_breaker_vote='Yea',
        )
        for official, position, word in [
            (self.official, MemberVote.Position.YES, 'Yea'),
            (init_public_official('John', 'Roe'), MemberVote.Position.NO, 'Nay'),
        ]:
            MemberVote.objects.create(
                recorded_vote=vote, public_official=official, position=position, recorded_position=word,
            )
        vote.refresh_from_db()
        self.assertIsNone(vote.legislation)
        self.assertEqual(vote.tie_breaker_vote, 'Yea')
        self.assertTrue(vote.totals_match())

    def test_vote_for_a_named_candidate(self):
        vote = self.init_vote(question='Election of the Speaker', other_count=1)
        MemberVote.objects.create(
            recorded_vote=vote, public_official=self.official,
            position=MemberVote.Position.OTHER, recorded_position='Smith',
        )
        self.assertTrue(vote.totals_match())

    def test_vote_number_is_unique_within_chamber_and_year(self):
        self.init_vote()
        self.init_vote(public_office=self.senate)
        self.init_vote(session_number=2)
        with self.assertRaises(IntegrityError), transaction.atomic():
            self.init_vote()

    def test_member_votes_once(self):
        vote = self.init_vote()
        details = {
            'recorded_vote': vote, 'public_official': self.official,
            'position': MemberVote.Position.YES, 'recorded_position': 'Yea',
        }
        MemberVote.objects.create(**details)
        with self.assertRaises(IntegrityError), transaction.atomic():
            MemberVote.objects.create(**details)

    def test_state_vote_without_a_number_or_matched_member(self):
        """Some state records have no vote number, and list voters only by name."""
        self.init_vote(number=None)
        vote = self.init_vote(number=None)
        details = {'recorded_vote': vote, 'position': MemberVote.Position.YES, 'recorded_position': 'yes'}
        MemberVote.objects.create(recorded_name='Doe', **details)
        MemberVote.objects.create(recorded_name='Roe', **details)
        with self.assertRaises(IntegrityError), transaction.atomic():
            MemberVote.objects.create(**details)

    def test_bill_is_unique_and_has_several_committees(self):
        for name in ('Judiciary', 'Rules'):
            self.bill.committees.add(LegislativeCommittee.objects.create(name=name, public_office=self.house))
        self.assertEqual(self.bill.committees.count(), 2)
        with self.assertRaises(IntegrityError), transaction.atomic():
            Legislation.objects.create(
                legislative_session=self.session, public_office=self.house,
                type=Legislation.Type.BILL, number='1',
            )

    def test_redrawn_district_lookup(self):
        """One address can change districts when a new Congress uses new lines."""
        next_session = LegislativeSession.objects.create(
            name='120th Congress', session_id='120', governing_body=self.congress,
        )
        districts = [
            PoliticalSubdivision.objects.create(name=f'District {n}', district=n, public_office=self.house)
            for n in (1, 2)
        ]
        west, east = (-80, 40, -78, 42), (-78, 40, -76, 42)
        for session, boxes in ((self.session, (west, east)), (next_session, (east, west))):
            for district, box in zip(districts, boxes):
                boundary = Boundary.objects.create(
                    name=district.name, level='congressional', geoid=f'420{district.district}',
                    cdsessn=session.session_id, geom=MultiPolygon(Polygon.from_bbox(box)),
                )
                SubdivisionBoundary.objects.create(
                    political_subdivision=district, legislative_session=session, boundary=boundary,
                )

        address = Point(-79, 41, srid=4326)
        for session, district in ((self.session, districts[0]), (next_session, districts[1])):
            found = PoliticalSubdivision.objects.get(
                session_boundaries__legislative_session=session,
                session_boundaries__boundary__geom__contains=address,
            )
            self.assertEqual(found, district)

    def test_concurrent_resolution_name(self):
        resolution = Legislation(
            public_office=self.house, type=Legislation.Type.CONCURRENT_RESOLUTION, number='5',
        )
        self.assertEqual(resolution.name(), 'H.Con.Res. 5')


# Test DB initializers for above test cases

class DistrictImportTests(TestCase):
    """Loads a made-up state with two districts, written like the Census files."""

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)
        for name, value in (('VOTING_DISTRICTS', 2), ('DELEGATE_DISTRICTS', 0)):
            patch = mock.patch(f'lobbying.districts.{name}', value)
            patch.start()
            self.addCleanup(patch.stop)
        # The state runs out to sea; its shoreline stops at 10 degrees north.
        self.state = Boundary.objects.create(
            name='Testland', level='state', geoid='39', stusps='TL',
            geom_simplified=MultiPolygon(Polygon.from_bbox((0, 0, 10, 10)), srid=4326),
        )

    def test_abolished_state_district_leaves_the_map(self):
        path = self.census_file(120, 5, codes=('001', '002', 'ZZZ'))
        self.assertEqual(load_chamber('upper_legislative', 'Districts', 2, path), 2)
        path = self.census_file(120, 5, codes=('001', '003', 'ZZZ'))
        load_chamber('upper_legislative', 'Districts', 2, path)
        on_map = Boundary.objects.filter(level='upper_legislative', geom_simplified__isnull=False)
        self.assertEqual(set(on_map.values_list('geoid', flat=True)), {'39001', '39003'})
        self.assertTrue(Boundary.objects.filter(geoid='39002').exists())
        with self.assertRaisesMessage(ImportProblem, 'Expected 9'):
            load_chamber('upper_legislative', 'Districts', 9, path)

    def census_file(self, congress, dividing_line, codes=('01', '02', 'ZZ')):
        boxes = [(0, 0, dividing_line, 12), (dividing_line, 0, 10, 12), (0, 12, 10, 13)]
        path = self.folder / f'{congress}-{dividing_line}.geojson'
        path.write_text(json.dumps({
            'type': 'FeatureCollection',
            'name': f'{congress}th Congressional Districts',
            'features': [{
                'type': 'Feature',
                'properties': {
                    'GEOID': f'39{code}', 'GEOIDFQ': f'5001900US39{code}', 'CDSESSN': str(congress),
                    'NAMELSAD': f'Congressional District {code}', 'LSY': '2026', 'ALAND': 1, 'AWATER': 1,
                    'INTPTLAT': '+1', 'INTPTLON': '+1',
                },
                'geometry': json.loads(Polygon.from_bbox(box).geojson),
            } for code, box in zip(codes, boxes)],
        }))
        return path

    def test_redrawn_district_is_the_same_district(self):
        load_districts(120, self.census_file(120, 7))
        load_districts(119, self.census_file(119, 3))
        load_districts(119, self.census_file(119, 3))

        self.assertEqual(Boundary.objects.filter(level='congressional').count(), 4)
        self.assertEqual(PoliticalSubdivision.objects.count(), 2)
        moved = Point(5, 5, srid=4326)
        for congress, number in (('119', 2), ('120', 1)):
            district = PoliticalSubdivision.objects.get(
                session_boundaries__legislative_session__session_id=congress,
                session_boundaries__boundary__geom__contains=moved,
            )
            self.assertEqual(district.district, number)
            self.assertEqual(district.boundary.cdsessn, '120')

    def test_outlines_stop_at_the_shoreline(self):
        load_districts(120, self.census_file(120, 7))
        district = Boundary.objects.get(cdsessn='120', geoid='3901')
        self.assertEqual(district.geom.extent, (0, 0, 7, 12))
        self.assertEqual(district.geom_simplified.extent, (0, 0, 7, 10))

    def test_wrong_file_saves_nothing(self):
        for path, message in (
            (self.census_file(119, 3), 'not for the 120th'),
            (self.census_file(120, 3, codes=('01',)), 'found 1'),
        ):
            with self.assertRaisesMessage(ImportProblem, message):
                load_districts(120, path)
            self.assertFalse(Boundary.objects.filter(level='congressional').exists())
            self.assertFalse(PoliticalSubdivision.objects.exists())


def init_political_party(name='Peace Party'):
    return PoliticalParty.objects.create(name=name)


def init_governing_body():
    boundary = Boundary.objects.create(name='Pennsylvania', level='state')
    return GoverningBody.objects.create(
        name='Pennsylvania State Government',
        level=GoverningBody.Level.STATE,
        boundary=boundary,
    )


def init_public_office(name='State Senator'):
    return PublicOffice.objects.create(name=name, governing_body=init_governing_body())


def init_political_subdivision(name='Test District'):
    return PoliticalSubdivision.objects.create(
        boundary=init_boundary(),
        public_office=init_public_office(),
        name=name,
    )


def init_public_official(first_name='Jane', last_name='Doe'):
    person = Person.objects.create(first_name=first_name, last_name=last_name)
    return PublicOfficial.objects.create(person=person, political_party=init_political_party())


def init_position(political_subdivision, public_official):
    return PublicOfficialPosition.objects.create(
        name='State Senator',
        public_office=political_subdivision.public_office,
        political_subdivision=political_subdivision,
        public_official=public_official,
    )
