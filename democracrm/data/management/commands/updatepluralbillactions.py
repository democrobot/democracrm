from django.db import connections
from django.core.management.base import BaseCommand, CommandError

from lobbying.models import LegislationAction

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
                uuid = row[0].split('/')[1]
                print(uuid)
        #         obj, created = LegislationAction.objects.update_or_create(
        #             abbreviation=row[2],
        #             defaults={
        #                 'name': row[1],
        #                 'initial': row[3],
        #             },
        #             create_defaults={
        #                 'name': row[1],
        #                 'abbreviation': row[2],
        #                 'initial': row[3],
        #             },
        #         )
        #         print(type(obj.name))
        #         if created:
        #             total_created += 1
        #         else:
        #             total_updated += 1

        
        # print(f'{total_updated} records updated, {total_created} records created')
