from django.db import IntegrityError, transaction
from django.test import TestCase

from ..models import Boundary, ExternalIdentifier, Person


class ExternalIdentifierTests(TestCase):

    def setUp(self):
        self.person = Person.objects.create(first_name='Jane', last_name='Doe')
        self.person.identifiers.create(scheme=ExternalIdentifier.BIOGUIDE, value='D000000')

    def test_find(self):
        find = ExternalIdentifier.objects.find
        self.assertEqual(find(Person, 'bioguide', 'D000000'), self.person)
        self.assertIsNone(find(Person, 'bioguide', 'X000000'))
        self.assertIsNone(find(Person, 'lis', 'D000000'))

    def test_id_belongs_to_one_record(self):
        other = Person.objects.create(first_name='John', last_name='Roe')
        with self.assertRaises(IntegrityError), transaction.atomic():
            other.identifiers.create(scheme=ExternalIdentifier.BIOGUIDE, value='D000000')

    def test_deleted_with_its_record(self):
        self.person.delete()
        self.assertFalse(ExternalIdentifier.objects.exists())


class CongressionalDistrictTests(TestCase):

    def test_one_boundary_per_congress(self):
        details = {'name': 'District 1', 'level': 'congressional', 'geoid': '4201'}
        Boundary.objects.create(cdsessn='119', **details)
        Boundary.objects.create(cdsessn='120', **details)
        with self.assertRaises(IntegrityError), transaction.atomic():
            Boundary.objects.create(cdsessn='120', **details)
