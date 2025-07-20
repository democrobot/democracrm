from django.db import connections
from django.core.exceptions import ObjectDoesNotExist
from django.core.management.base import BaseCommand, CommandError

from core.models.entities import Person


class Command(BaseCommand):
    help = 'Checks for updates to PA people records from Plural bulk data'

    # def add_arguments(self, parser):
    #     parser.add_argument('office', nargs='+', type=str)
    #     parser.add_argument('data_file', nargs='+', type=str)

    def handle(self, *args, **options):
        creates = 0
        updates = 0
        with connections["datalake"].cursor() as cursor:
            
            # Get all existing people from the model and report how many there are
            people = Person.objects.all()
            print(f'There are {people.count()} people currently in the model')

            # Get all people in the Plural import and report how many there are
            cursor.execute("select given_name, family_name, birth_date, death_date, gender," \
            "current_party, current_chamber, current_district, substring(id from 12) as guid " \
            "from staging.pa_public_official_people")

            rows = cursor.fetchall()
            print(f'There are {len(rows)} people currently in the table')

            # Check which existing people are already in the list
            # TODO: what about existing people without OCD IDs? They throw DoesNotExist error that needs to be caught.
            for row in rows:
                try:
                    person = Person.objects.get(ocd_person_id=row[8])
                    print(f'{person} matched and will be updated')
                    updates += 1
                except ObjectDoesNotExist:
                    # if person:
                    #     print(f'{person} matches no ID')
                    # print(f'Person matching row {row[8]} not found')
                    creates += 1
        
        print(f'{updates} people to update, {creates} to be created')
