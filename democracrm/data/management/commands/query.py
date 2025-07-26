from django.db import connections
from django.core.exceptions import ObjectDoesNotExist
from django.core.management.base import BaseCommand, CommandError

from core.models.entities import Person
from lobbying.models import PoliticalParty


class Command(BaseCommand):
    help = 'Checks for updates to PA people records from Plural bulk data'

    # def add_arguments(self, parser):
    #     parser.add_argument('office', nargs='+', type=str)
    #     parser.add_argument('data_file', nargs='+', type=str)

    def handle(self, *args, **options):
        total_created = 0
        total_updated = 0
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
                obj, created = Person.objects.update_or_create(
                    ocd_person_id=row[8],
                    defaults={
                        'first_name': row[0],
                        'last_name': row[1],
                        'birth_date': None if row[2] == '' else row[2],  # Blank data strings not accepted
                        'death_date': None if row[3] == '' else row[3],
                        'sex': row[4].lower(),
                        'political_party': PoliticalParty.objects.get(name=row[5])
                    },
                    create_defaults={
                        'first_name': row[0],
                        'last_name': row[1],
                        'birth_date': None if row[2] == '' else row[2],
                        'death_date': None if row[3] == '' else row[3],
                        'sex': row[4].lower(),
                        'political_party': PoliticalParty.objects.get(name=row[5]),
                        'ocd_person_id': row[8]
                    },
                )
                print(type(obj.birth_date))
                if created:
                    total_created += 1
                else:
                    total_updated += 2

        
        print(f'{total_updated} people updated, {total_created} people created')
