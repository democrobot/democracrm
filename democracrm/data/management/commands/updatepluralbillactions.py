from django.db import connections
from django.core.management.base import BaseCommand, CommandError

from lobbying.models import Legislation, LegislationAction

class Command(BaseCommand):
    help = 'Checks for updates to PA public offices from data lake'

    # def add_arguments(self, parser):
    #     parser.add_argument('office', nargs='+', type=str)
    #     parser.add_argument('data_file', nargs='+', type=str)

    def handle(self, *args, **options):
        total_created = 0
        total_updated = 0
        with connections["datalake"].cursor() as cursor:
            
            actions = LegislationAction.objects.all()
            print(f'There are {actions.count()} records currently in the model')

            cursor.execute("select * from staging.pa_monthly_bill_actions")

            rows = cursor.fetchall()
            print(f'There are {len(rows)} records currently in the table')

            for row in rows:
                uuid = row[0]
                legislation = Legislation.objects.get(ocd_bill=row[1].split('/')[1])
                description = row[3]
                timestamp = row[4]
                classification = row[5]
                order = row[6]

                obj, created = LegislationAction.objects.update_or_create(
                    plural_id=uuid,
                    defaults={
                        'legislation': legislation,
                        'description': description,
                        'timestamp': timestamp,
                        'classification': classification,
                        'order': order,
                    },
                    create_defaults={
                        'plural_id': uuid,
                        'legislation': legislation,
                        'description': description,
                        'timestamp': timestamp,
                        'classification': classification,
                        'order': order,
                    },
                )
                print(type(obj))
                if created:
                    total_created += 1
                else:
                    total_updated += 1

        
        print(f'{total_updated} records updated, {total_created} records created')
