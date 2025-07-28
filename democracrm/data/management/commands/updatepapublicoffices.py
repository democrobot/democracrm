from django.db import connections
from django.core.management.base import BaseCommand, CommandError

from lobbying.models import GoverningBody, PublicOffice

class Command(BaseCommand):
    help = 'Checks for updates to PA public offices from data lake'

    # def add_arguments(self, parser):
    #     parser.add_argument('office', nargs='+', type=str)
    #     parser.add_argument('data_file', nargs='+', type=str)

    def handle(self, *args, **options):
        total_created = 0
        total_updated = 0
        with connections["datalake"].cursor() as cursor:
            
            # Get all existing sessions from the model and report how many there are
            offices = PublicOffice.objects.all()
            print(f'There are {offices.count()} sessions currently in the model')

            # Get all sessions in the data lake import and report how many there are
            cursor.execute("select * from pa_public_offices")

            rows = cursor.fetchall()
            print(f'There are {len(rows)} PA public offices currently in the table')

            # Check which existing boundaries are already in the list
            pennsylvania = GoverningBody.objects.get(name='Pennsylvania')
            for row in rows:
                uuid = row[0].split('/')[1]
                print(uuid)
                obj, created = PublicOffice.objects.update_or_create(
                    ocd_organization=uuid,
                    defaults={
                        'name': row[4],
                        #'classification': row[7],
                        #'public_office': row
                        'sources': row[8],
                        'links': row[9],
                        'other_names': row[10],
                    },
                    create_defaults={
                        'ocd_organization': uuid,
                        'name': row[4],
                        #'classification': row[7],
                        #'public_office': row
                        'sources': row[8],
                        'links': row[9],
                        'other_names': row[10],
                    },
                )
                print(type(obj.name))
                if created:
                    total_created += 1
                else:
                    total_updated += 1

        
        print(f'{total_updated} sessions updated, {total_created} sessions created')
