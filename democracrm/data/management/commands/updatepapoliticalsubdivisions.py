from django.db import connections
from django.core.management.base import BaseCommand, CommandError

from core.models.places import Boundary
from lobbying.models import PoliticalSubdivision, PublicOffice


class Command(BaseCommand):
    help = 'Checks for updates to PA subdivision records from US Census bulk data'

    # def add_arguments(self, parser):
    #     parser.add_argument('office', nargs='+', type=str)
    #     parser.add_argument('data_file', nargs='+', type=str)

    def handle(self, *args, **options):
        total_created = 0
        total_updated = 0
        with connections["datalake"].cursor() as cursor:
            
            # Get all existing subdivisions from the model and report how many there are
            subdivisions = PoliticalSubdivision.objects.all()
            print(f'There are {subdivisions.count()} subdivisions currently in the model')

            # Get all boundaries in the US Census import and report how many there are
            cursor.execute("select * from public.pa_political_subdivisions")

            rows = cursor.fetchall()
            print(f'There are {len(rows)} PA political subdivisions currently in the table')

            # Check which existing boundaries are already in the list
            for row in rows:
                obj, created = PoliticalSubdivision.objects.update_or_create(
                    name=row[1],
                    defaults={
                        'boundary': Boundary.objects.get(geoidfq=row[2]),
                        'district': row[3],
                        'seats': row[4],
                        'public_office': PublicOffice.objects.get(name=row[5]),
                    },
                    create_defaults={
                        'name': row[1],
                        'boundary': Boundary.objects.get(geoidfq=row[2]),
                        'district': row[3],
                        'seats': row[4],
                        'public_office': PublicOffice.objects.get(name=row[5]),
                    },
                )
                print(type(obj.name))
                if created:
                    total_created += 1
                else:
                    total_updated += 2

        
        print(f'{total_updated} subdivisions updated, {total_created} subdivisions created')
