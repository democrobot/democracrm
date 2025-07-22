from django.db import connections
from django.core.exceptions import ObjectDoesNotExist
from django.core.management.base import BaseCommand, CommandError

from core.models.places import Boundary


class Command(BaseCommand):
    help = 'Checks for updates to PA state legislative records from US Census bulk data'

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
            cursor.execute("select * from public.pa_legislative_districts")

            rows = cursor.fetchall()
            print(f'There are {len(rows)} PA legislative districts currently in the table')

            # Check which existing boundaries are already in the list
            pennsylvania = Boundary.objects.get(name='Pennsylvania')
            for row in rows:
                obj, created = Boundary.objects.update_or_create(
                    geoidfq=row[2],
                    defaults={
                        'geoid': row[1],
                        'chamber': row[3],
                        'level': Boundary.LEVEL_CHOICES[3][0] if row[3] == 'Senate' else Boundary.LEVEL_CHOICES[4][0],
                        'name': row[4],
                        'namelsad': row[4],
                        'lsy': row[5],
                        'geom': row[6],
                        'parent': pennsylvania,
                    },
                    create_defaults={
                        'geoid': row[1],
                        'geoidfq': row[2],
                        'chamber': row[3],
                        'level': Boundary.LEVEL_CHOICES[3][0] if row[3] == 'Senate' else Boundary.LEVEL_CHOICES[4][0],
                        'name': row[4],
                        'namelsad': row[4],
                        'lsy': row[5],
                        'geom': row[6],
                        'parent': pennsylvania,
                    },
                )
                print(type(obj.name))
                if created:
                    total_created += 1
                else:
                    total_updated += 2

        
        print(f'{total_updated} boundaries updated, {total_created} boundaries created')
