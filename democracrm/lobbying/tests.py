from datetime import date
from unittest import expectedFailure

from django.core.exceptions import ValidationError
from django.test import TestCase

from core.models import Boundary, Person
from core.tests import init_boundary

from .models import (
    GoverningBody,
    Legislation,
    LegislationTracker,
    PoliticalParty,
    PoliticalSubdivision,
    PublicOffice,
    PublicOfficial,
    PublicOfficialPosition,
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


# Test DB initializers for above test cases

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
