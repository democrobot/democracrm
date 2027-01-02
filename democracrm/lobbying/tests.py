import json
import tempfile
from datetime import date
from pathlib import Path
from unittest import expectedFailure, mock

import requests
from django.contrib.gis.geos import MultiPolygon, Point, Polygon
from django.core.cache import cache
from django.core.exceptions import ImproperlyConfigured, ValidationError
from django.db import IntegrityError, transaction
from django.test import SimpleTestCase, TestCase
from geocodio.exceptions import GeocodioDataError

from core.models import Boundary, ExternalIdentifier, Person
from core.tests import init_boundary

from .congress import congress_session, house, seats, seats_for_point
from .districts import ImportProblem, load_chamber, load_districts
from .bills import BillImportProblem, load_bills, plain_text, read_bill, status
from .biographies import match_biographies, read_biographies
from .members import MemberImportProblem, load_members
from .models import (
    GoverningBody,
    Legislation,
    LegislationTracker,
    LegislativeCommittee,
    LegislativeCommitteeRole,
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


def square(x, y, size=1):
    return MultiPolygon(Polygon.from_bbox((x, y, x + size, y + size)), srid=4326)


class MemberFixture(TestCase):
    """A made-up Congress: Ohio has two districts, and DC has a delegate."""

    today = date(2026, 6, 1)

    def setUp(self):
        for patch in (
            mock.patch('lobbying.members.MINIMUM_MEMBERS', 1),
            mock.patch('lobbying.congress.LOADED_HOUSE', 1),
        ):
            patch.start()
            self.addCleanup(patch.stop)
        self.session = congress_session(119)
        self.ohio = Boundary.objects.create(name='Ohio', level='state', geoid='39', stusps='OH')
        capital = Boundary.objects.create(name='DC', level='state', geoid='11', stusps='DC')
        for x, (code, state) in enumerate([('3901', self.ohio), ('3902', self.ohio), ('1198', capital)]):
            district = PoliticalSubdivision.objects.create(name=f'District {code}', public_office=house())
            ExternalIdentifier.objects.create(
                content_object=district, scheme=ExternalIdentifier.CENSUS_DISTRICT, value=code,
            )
            boundary = Boundary.objects.create(
                name=code, level='congressional', cdsessn='119', geoid=code, parent=state,
                geom=square(x, 0), geom_simplified=square(x, 0),
            )
            SubdivisionBoundary.objects.create(
                political_subdivision=district, legislative_session=self.session, boundary=boundary,
            )
        Boundary.objects.filter(stusps='OH').update(geom_simplified=square(0, 0, 2))
        self.data = {
            'legislators-current': [
                self.member('A1', 'Ann', self.term('OH', 1)),
                self.member('B1', 'Bob', self.term('DC', 0)),
                self.member('S1', 'Sue', self.term('OH', start='2023-01-03', end='2029-01-03', senate_class=1)),
                self.member('T1', 'Tom', self.term('OH', start='2021-01-03', end='2027-01-03', senate_class=3)),
            ],
            'legislators-historical': [
                self.member('C1', 'Cal', self.term('OH', 2, end='2026-03-01')),
                self.member('D1', 'Dee', self.term('OH', 2, start='2023-01-03', end='2025-01-03')),
            ],
            'legislators-district-offices': [
                {'id': {'bioguide': 'A1'}, 'offices': [
                    {'id': 'A1-akron', 'city': 'Akron', 'state': 'OH', 'zip': '44308', 'address': '1 Main St.',
                     'suite': 'Suite 2', 'phone': '330-555-0100'},
                ]},
            ],
            'photos': {'A1'},
            'biographies': [('ANN TEST', 'ANN TEST, Democrat, of Akron, OH; born in Akron, OH, May 4, 1971')],
            'committees-current': [{
                'type': 'house', 'name': 'House Committee on Tests', 'thomas_id': 'HSTS',
                'subcommittees': [{'name': 'Fixtures', 'thomas_id': '01'}],
            }],
            'committee-membership-current': {
                'HSTS': [
                    {'name': 'Ann', 'bioguide': 'A1', 'title': 'Chairwoman'}, {'name': 'Bob', 'bioguide': 'B1'},
                ],
                'HSTS01': [{'name': 'Bob', 'bioguide': 'B1', 'title': 'Ranking Member'}],
            },
        }

    @staticmethod
    def member(bioguide, first, term):
        return {
            'id': {'bioguide': bioguide},
            'name': {'first': first, 'last': 'Test', 'official_full': f'{first} Q. Test'},
            'bio': {'gender': 'F', 'birthday': '1970-01-01'},
            'terms': [term],
        }

    @staticmethod
    def term(state, district=None, start='2025-01-03', end='2027-01-03', senate_class=None):
        term = {'start': start, 'end': end, 'state': state, 'party': 'Democrat'}
        if senate_class:
            return term | {'type': 'sen', 'class': senate_class}
        return term | {'type': 'rep', 'district': district}

    def load(self):
        return load_members(self.data, self.today)

    def holders(self, x, today=None):
        found = seats_for_point(Point(x + 0.5, 0.5, srid=4326), today or self.today)
        return [[str(official) for official in seat.holders] for seat in found]


class MemberImportTests(MemberFixture):

    def test_a_place_finds_its_members(self):
        self.load()
        self.assertEqual(self.holders(0), [['Tom Q. Test', 'Sue Q. Test'], ['Ann Q. Test']])
        self.assertEqual(self.holders(2), [['Bob Q. Test']])
        self.assertIsNone(seats_for_point(Point(50, 50, srid=4326), self.today))

    def test_vacant_seat_remembers_who_left(self):
        self.load()
        _, seat = seats_for_point(Point(1.5, 0.5, srid=4326), self.today)
        self.assertEqual((seat.holders, seat.vacancies), ([], 1))
        self.assertEqual([str(official) for official in seat.former], ['Cal Q. Test'])
        self.assertEqual(self.holders(1, date(2026, 2, 1))[1], ['Cal Q. Test'])
        position = PublicOfficialPosition.objects.get(political_subdivision=seat.subdivision)
        self.assertIsNone(position.public_official)
        self.assertFalse(Person.objects.filter(first_name='Dee').exists())

    def test_running_again_updates_the_same_records(self):
        first = self.load()
        self.data['legislators-current'][0]['name']['last'] = 'Renamed'
        self.data['committee-membership-current']['HSTS'].pop()
        self.load()
        self.assertEqual(first['people'], 5)
        self.assertEqual(Person.objects.count(), 5)
        self.assertEqual(PublicOfficial.objects.count(), 5)
        self.assertEqual(Person.objects.get(first_name='Ann').last_name, 'Renamed')
        left = LegislativeCommitteeRole.objects.get(committee__name='House Committee on Tests', type='member')
        self.assertEqual(left.service_end, self.today)

    def test_committees(self):
        self.load()
        sub = ExternalIdentifier.objects.find(
            LegislativeCommittee, ExternalIdentifier.CONGRESS_COMMITTEE, 'hsts01',
        )
        self.assertEqual(sub.parent.name, 'House Committee on Tests')
        role = sub.parent.legislativecommitteerole_set.get(type='chair')
        self.assertEqual((str(role.public_official), role.is_leadership), ('Ann Q. Test', True))

    def test_problem_data_saves_nothing(self):
        self.data['legislators-historical'][0]['terms'][0]['district'] = 9
        with self.assertRaisesMessage(MemberImportProblem, 'No district 3909'):
            self.load()
        with mock.patch('lobbying.members.MINIMUM_MEMBERS', 99), self.assertRaises(MemberImportProblem):
            self.load()
        self.assertFalse(Person.objects.exists())

    def test_person_page(self):
        ann = self.data['legislators-current'][0]
        ann['bio']['birthday'] = '1971-05-04'  # Everyone here is called Test
        ann['terms'] = [
            self.term('OH', 9, start='2019-01-03', end='2021-01-03'),
            self.term('OH', 1, start='2023-01-03', end='2025-01-03'),
            self.term('OH', 1) | {
                'office': '5 Test Building', 'address': '5 Test Building Washington DC 20515', 'phone': '202-555-0100',
            },
        ]
        counts = self.load()
        self.assertEqual((counts['photos'], counts['offices']), (1, 2))
        person = Person.objects.get(first_name='Ann')
        response = self.client.get(f'/people/{person.pk}/')
        for text in (
            'images/congress/225x275/A1.jpg', '5 Test Building', 'Washington, DC 20515', '330-555-0100',
            'January 3, 2023 to January 3, 2027', 'Ohio Congressional District 9 (Democratic): January 3, 2019',
            'House Committee on Tests (Chairwoman)', 'of Akron, OH; born in Akron',
        ):
            self.assertContains(response, text)
        self.assertNotContains(response, 'January 3, 2025')

    def test_offices_follow_the_source(self):
        self.load()
        official = PublicOfficial.objects.get(person__first_name='Ann')
        by_hand = official.contacts.create(first_name='Press', last_name='Desk')
        offices = self.data['legislators-district-offices'][0]['offices']
        offices[0]['phone'] = '330-555-0199'
        self.load()
        self.assertEqual(official.contacts.get(title='Akron office').work_phone, '330-555-0199')
        self.assertNotContains(self.client.get(f'/people/{official.person_id}/'), 'Press')
        offices.clear()
        self.load()
        self.assertEqual(list(official.contacts.all()), [by_hand])

    def test_people_who_never_held_office_have_no_page(self):
        private = Person.objects.create(first_name='Pat', last_name='Private')
        self.assertEqual(self.client.get(f'/people/{private.pk}/').status_code, 404)

    def test_missing_members_are_not_shown_as_vacancies(self):
        self.load()
        later = congress_session(120)
        self.assertIsNone(seats(PoliticalSubdivision.objects.all(), later, date(2027, 1, 4)))

    def test_state_page(self):
        self.load()
        with mock.patch('lobbying.congress.date') as today:
            today.today.return_value = self.today
            response = self.client.get('/us/oh/')
        self.assertContains(response, 'Sue Q. Test')
        self.assertContains(response, 'Ann Q. Test')
        self.assertContains(response, 'Vacant')
        self.assertContains(response, 'Cal Q. Test</a>, until March 1, 2026')

    def look_up(self, **geocoder):
        with (
            mock.patch('core.views.geocode_address', **geocoder),
            mock.patch('lobbying.congress.date') as today,
        ):
            today.today.return_value = self.today
            return self.client.post('/address-lookup', {'address': '1 Test St'})

    def test_address_lookup(self):
        self.load()
        place = {'formatted_address': '1 Test St, Ohio', 'location': {'lat': 0.5, 'lng': 0.5}}
        response = self.look_up(return_value={'results': [place]})
        for name in ('Ann Q. Test', 'Sue Q. Test', 'Tom Q. Test', '1 Test St, Ohio'):
            self.assertContains(response, name)

    def test_address_lookup_problems(self):
        self.assertContains(self.look_up(return_value={'results': []}), 'couldn’t find that address')
        self.assertContains(self.look_up(side_effect=GeocodioDataError('no')), 'couldn’t find that address')
        for error in (ImproperlyConfigured('no key'), requests.ConnectionError()):
            self.assertContains(self.look_up(side_effect=error), 'isn’t available right now')
        self.assertRedirects(self.client.post('/address-lookup', {}), '/')
        self.assertRedirects(self.client.get('/address-lookup'), '/')


class BiographyTests(SimpleTestCase):

    def member(self, last, state, birthday='1970-01-01'):
        return {
            'id': {'bioguide': last + state}, 'name': {'last': last}, 'bio': {'birthday': birthday},
            'terms': [{'state': state}],
        }

    def test_reads_whole_biographies_and_nothing_else(self):
        text = (
            'SENATORS\n\nANN McTEST, JR., Democrat, of Akron, OH; born in Parma, \nOH; member, 2018-\n24; done.\n\n'
            '   Congressional Office\n\nAnn Test, Democrat, of Akron; a staff list\n'
        )
        self.assertEqual(read_biographies(text), [(
            'ANN McTEST, JR.', 'ANN McTEST, JR., Democrat, of Akron, OH; born in Parma, OH; member, 2018-24; done.',
        )])

    def test_matches_only_when_sure(self):
        ohio, texas = self.member('Test', 'OH'), self.member('Test', 'TX', '1980-02-03')

        def match(biography, *members):
            return list(match_biographies([(biography.split(',')[0], biography)], members))

        dated = 'ANN TEST, Democrat, of Nowhere; born February 3, 1980; lawyer'
        wrong_date = 'ANN TEST, Democrat, of Akron, OH; born June 3, 1999; lawyer'
        self.assertEqual(match(dated, ohio, texas), ['TestTX'])
        self.assertEqual(match(wrong_date, ohio, texas), ['TestOH'])
        self.assertEqual(match(wrong_date, ohio, self.member('Test', 'OH', '1990-01-01')), [])
        self.assertEqual(match(wrong_date, self.member('Other', 'OH')), [])


class BillStatusTests(SimpleTestCase):

    def status(self, bill_type, *codes):
        """Codes are oldest first. '17000+' is a passage with an amendment."""
        actions = [
            {'code': code.rstrip('+'), 'text': 'Passed with an amendment.' if code.endswith('+') else 'Passed.'}
            for code in codes
        ]
        return str(status(bill_type, actions, became_law=False))

    def test_stages(self):
        for bill_type, codes, expected in [
            ('bill', ['1000'], 'introduced'),
            ('bill', ['1000', '5000'], 'reported'),
            ('bill', ['8000'], 'passed-one-chamber'),
            ('bill', ['8000', '17000'], 'passed-both-chambers'),
            ('bill', ['8000', '17000+'], 'resolving-differences'),
            ('bill', ['8000', '18000'], 'failed-one-chamber'),
            ('bill', ['9000', '8000'], 'passed-one-chamber'),
            ('bill', ['8000', '17000', '28000'], 'to-president'),
            ('bill', ['28000', '31000', '33000'], 'vetoed'),
            # The President's action has the same code for a signature and a veto
            ('bill', ['28000', '31000', 'E30000'], 'vetoed'),
            ('bill', ['28000', '36000'], 'became-law'),
            ('simple_resolution', ['8000'], 'adopted'),
            ('simple_resolution', ['9000'], 'rejected'),
            ('concurrent_resolution', ['8000'], 'passed-one-chamber'),
            ('concurrent_resolution', ['8000', '17000'], 'adopted'),
        ]:
            with self.subTest(codes=codes, type=bill_type):
                self.assertEqual(self.status(bill_type, *codes), expected)

    def test_agreeing_to_changes(self):
        def after(text):
            return str(status('bill', [
                {'code': '17000', 'text': 'Passed'}, {'code': '8000', 'text': 'Passed, as amended'},
                {'code': '20500', 'text': text},
            ], became_law=False))
        self.assertEqual(
            after('Senate agreed to the House amendments to S. 1 by Yea-Nay Vote. 71 - 27.'), 'passed-both-chambers',
        )
        self.assertEqual(
            after('Motion to agree to the House amendment Failed by Yea-Nay Vote.'), 'resolving-differences',
        )

    def test_summary_text(self):
        self.assertEqual(
            plain_text('<p><b>Test Act</b></p><p>This bill</p> <ul><li>adds R&amp;D</li><li>ends</li></ul>'),
            'Test Act\nThis bill\n• adds R&D\n• ends',
        )


class BillTests(MemberFixture):

    def setUp(self):
        super().setUp()
        cache.clear()
        self.load()

    def xml(self, number=1, updated='2025-02-01T00:00:00Z', extra='', actions='', title='Test Act', code='HR'):
        return f"""<billStatus><bill><number>{number}</number><type>{code}</type><congress>119</congress>
            <introducedDate>2025-01-09</introducedDate><updateDateIncludingText>{updated}</updateDateIncludingText>
            <title>{title}</title><policyArea><name>Housing</name></policyArea>
            <sponsors><item><bioguideId>A1</bioguideId></item></sponsors>
            <cosponsors><item><bioguideId>B1</bioguideId></item><item><bioguideId>C1</bioguideId>
            <sponsorshipWithdrawnDate>2025-02-01</sponsorshipWithdrawnDate></item></cosponsors>
            <committees><item><systemCode>hsts00</systemCode></item></committees>
            <actions>{actions}<item><actionDate>2025-01-09</actionDate><text>Introduced in House</text>
            <type>IntroReferral</type><actionCode>1000</actionCode></item><item><actionDate>2025-01-09</actionDate>
            <text>Introduced in House</text><type>IntroReferral</type><actionCode>Intro-H</actionCode></item></actions>
            {extra}</bill></billStatus>"""

    def load_bills(self, *files, **options):
        return load_bills(119, [read_bill('hr', content) for content in files], **options)

    def test_a_bill_and_its_pages(self):
        self.load_bills(self.xml(), self.xml(2, title='Other Act'))
        response = self.client.get('/bills/119/hr/1/')
        for text in ('H.R. 1', 'Test Act', 'Ann Q. Test', 'Bob Q. Test', 'House Committee on Tests', 'Housing'):
            self.assertContains(response, text)
        self.assertNotContains(response, 'Cal Q. Test')  # Withdrew
        self.assertContains(response, 'Introduced in House', count=1)
        self.assertEqual(self.client.get('/bills/119/hr/3/').status_code, 404)
        ann = Person.objects.get(first_name='Ann')
        self.assertContains(self.client.get(f'/people/{ann.pk}/'), 'All 2 bills')
        for query, shown, hidden in [
            ('q=h.r.+1', 'Test Act', 'Other Act'), ('q=other', 'Other Act', 'Test Act'),
            (f'sponsor={ann.pk}&topic=Housing&status=introduced', 'Test Act', 'Nothing'),
        ]:
            response = self.client.get(f'/bills/?{query}')
            self.assertContains(response, shown)
            self.assertNotContains(response, hidden)
        self.assertContains(self.client.get('/bills/?status=vetoed'), '0 found')

    def test_api(self):
        self.load_bills(self.xml(), self.xml(2))
        found = self.client.get('/api/v1/bills?q=hr1&sponsor=a1').json()
        self.assertEqual((found['count'], found['items'][0]['id']), (1, '119/hr/1'))
        one = self.client.get('/api/v1/bills/119/hr/1').json()
        self.assertEqual([who['bioguide'] for who in one['sponsors'] + one['cosponsors']], ['A1', 'B1'])
        self.assertEqual(len(one['actions']), 1)
        self.assertEqual(self.client.get('/api/v1/bills/119/hr/9').status_code, 404)

    def test_running_again_saves_only_changes(self):
        self.load_bills(self.xml(), self.xml(2))
        law = '<laws><item><type>Public Law</type><number>119-1</number></item></laws>'
        counts = self.load_bills(self.xml(), self.xml(2, updated='2025-03-01T00:00:00Z', extra=law))
        self.assertEqual((counts['new'], counts['updated']), (0, 1))
        bill = Legislation.objects.get(number='2')
        self.assertEqual((bill.status, bill.law_number), ('became-law', 'Public Law 119-1'))
        self.assertEqual((bill.legislationaction_set.count(), bill.co_sponsors.count()), (1, 1))
        self.assertEqual(ExternalIdentifier.objects.filter(scheme=ExternalIdentifier.CONGRESS_BILL).count(), 2)

    def test_problem_files_save_nothing(self):
        self.load_bills(self.xml(), self.xml(2))
        with self.assertRaisesMessage(BillImportProblem, 'fewer than'):
            self.load_bills(self.xml(updated='2025-03-01T00:00:00Z'))
        with self.assertRaisesMessage(BillImportProblem, 'No member X9'):
            self.load_bills(self.xml(), self.xml(2), self.xml(3).replace('>A1<', '>X9<'))
        with self.assertRaises(BillImportProblem):
            self.load_bills(self.xml(code='S'))
        self.assertEqual(Legislation.objects.count(), 2)

    def test_expires_with_its_congress(self):
        self.load_bills(self.xml())
        bill = Legislation.objects.get()
        self.assertFalse(bill.has_expired(date(2027, 1, 2)))
        self.assertTrue(bill.has_expired(date(2027, 1, 3)))
        bill.status = 'became-law'
        self.assertFalse(bill.has_expired(date(2027, 1, 3)))


class ApiTests(MemberFixture):

    def setUp(self):
        super().setUp()
        cache.clear()
        self.data['legislators-current'][0]['terms'][0] |= {'office': '5 Test Building', 'phone': '202-555-0100'}
        self.load()
        today = mock.patch('lobbying.congress.date', wraps=date)
        today.start().today.return_value = self.today
        self.addCleanup(today.stop)

    def get(self, path, status=200):
        response = self.client.get(f'/api/v1{path}')
        self.assertEqual(response.status_code, status, response.content)
        return response.json()

    def test_members(self):
        found = self.get('/members')
        self.assertEqual(found['count'], 5)
        ann = next(member for member in found['items'] if member['bioguide'] == 'A1')
        self.assertEqual((ann['chamber'], ann['state'], ann['district']), ('house', None, '3901'))
        self.assertEqual(self.get('/members?chamber=senate&state=oh')['count'], 2)
        self.assertEqual(self.get('/members?limit=2')['items'][1:], found['items'][1:2])
        self.get('/members?chamber=lords', 400)
        self.get('/members?congress=120', 404)

    def test_one_member(self):
        official = PublicOfficial.objects.get(person__first_name='Ann')
        official.contacts.create(first_name='Press', last_name='Desk', work_phone='555-0123')
        ann = self.get('/members/a1')
        self.assertEqual([office['name'] for office in ann['offices']], ['Washington office', 'Akron office'])
        self.assertEqual(ann['committees'][0]['title'], 'Chairwoman')
        self.assertEqual(ann['terms'][0]['start'], '2025-01-03')
        Person.objects.create(first_name='Pat', last_name='Private').identifiers.create(
            scheme=ExternalIdentifier.BIOGUIDE, value='P1',
        )
        self.get('/members/P1', 404)

    def test_districts(self):
        first, second = self.get('/states/oh/districts')
        self.assertEqual(([m['name'] for m in first['members']], first['vacant']), (['Ann Q. Test'], False))
        self.assertEqual((second['members'], second['vacant']), ([], True))
        self.get('/states/zz/districts', 404)
        self.assertEqual(self.get('/states')[1], {'code': 'OH', 'name': 'Ohio'})

    def test_lookup(self):
        def look(latitude, longitude):
            return self.client.post(
                '/api/v1/lookup', {'latitude': latitude, 'longitude': longitude}, content_type='application/json',
            )
        senate_seats, house_seat = look(0.5, 0.5).json()
        self.assertEqual(len(senate_seats['members']), 2)
        self.assertEqual(house_seat['members'][0]['bioguide'], 'A1')
        self.assertEqual(look(50, 50).status_code, 404)
        self.assertEqual(look(95, 0).status_code, 422)

    def test_read_only_and_open_to_other_sites(self):
        self.assertEqual(self.client.delete('/api/v1/members/A1').status_code, 405)
        response = self.client.get('/api/v1/states', HTTP_ORIGIN='https://example.com')
        self.assertEqual(response['Access-Control-Allow-Origin'], '*')
        self.assertNotIn('Access-Control-Allow-Origin', self.client.get('/', HTTP_ORIGIN='https://example.com'))

    def test_rate_limit(self):
        for _ in range(120):
            self.client.get('/api/v1/states')
        self.get('/states', 429)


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
