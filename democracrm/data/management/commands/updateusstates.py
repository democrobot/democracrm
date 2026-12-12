from django.db import connections
from django.core.exceptions import ObjectDoesNotExist
from django.core.management.base import BaseCommand, CommandError

from core.models.places import Boundary


class Command(BaseCommand):
    help = 'Checks for updates to US state records from US Census bulk data'

    # def add_arguments(self, parser):
    #     parser.add_argument('office', nargs='+', type=str)
    #     parser.add_argument('data_file', nargs='+', type=str)

    def handle(self, *args, **options):
        total_created = 0
        total_updated = 0
        with connections["datalake"].cursor() as cursor:
            
            # Get all existing boundaries from the model and report how many there are
            boundaries = Boundary.objects.all()
            print(f'There are {boundaries.count()} boundaries currently in the model')

            # Get all boundaries in the US Census import and report how many there are
            cursor.execute("select * from public.state_data")

            rows = cursor.fetchall()
            print(f'There are {len(rows)} states currently in the table')

            # Check which existing boundaries are already in the list
            # TODO: The US record currently has to already exist. Make everything loadable.
            united_states = Boundary.objects.get(name='United States')
            for row in rows:
                obj, created = Boundary.objects.update_or_create(
                    geoidfq=row[3],
                    defaults={
                        'statens': row[1],
                        'geoid': row[2],
                        'stusps': row[4],
                        'name': row[5],
                        'level': Boundary.LEVEL_CHOICES[1][0],
                        'geom': row[6],
                        'parent': united_states,
                    },
                    create_defaults={
                        'statens': row[1],
                        'geoid': row[2],
                        'geoidfq': row[3],
                        'stusps': row[4],
                        'name': row[5],
                        'level': Boundary.LEVEL_CHOICES[1][0],
                        'geom': row[6],
                        'parent': united_states,
                    },
                )
                print(type(obj.name))
                if created:
                    total_created += 1
                else:
                    total_updated += 2

        
        print(f'{total_updated} boundaries updated, {total_created} boundaries created')
