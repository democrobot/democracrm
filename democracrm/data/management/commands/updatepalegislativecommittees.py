from django.db import connections
from django.core.management.base import BaseCommand, CommandError

from lobbying.models import PublicOffice, LegislativeCommittee

class Command(BaseCommand):
    help = 'Checks for updates to PA state legislative committees from Plural bulk data'

    # def add_arguments(self, parser):
    #     parser.add_argument('office', nargs='+', type=str)
    #     parser.add_argument('data_file', nargs='+', type=str)

    def handle(self, *args, **options):
        total_created = 0
        total_updated = 0
        with connections["datalake"].cursor() as cursor:
            
            # Get all existing sessions from the model and report how many there are
            committees = LegislativeCommittee.objects.all()
            print(f'There are {committees.count()} sessions currently in the model')

            # Get all sessions in the data lake import and report how many there are
            cursor.execute("select * from staging.pa_monthly_organizations")

            rows = cursor.fetchall()
            print(f'There are {len(rows)} PA legislative committees currently in the table')

            # Check which existing boundaries are already in the list
            pa_senate = PublicOffice.objects.get(name='PA General Assembly')
            for row in rows:
                if row[7] == 'committee':
                    uuid = row[0].split('/')[1]
                    obj, created = LegislativeCommittee.objects.update_or_create(
                        ocd_organization=uuid,
                        defaults={
                            'name': row[4],
                            #'classification': row[7],
                            'public_office': PublicOffice.objects.get(ocd_organization=row[5].split('/')[1]),
                            'sources': row[8],
                            'links': row[9],
                            'other_names': row[10],
                        },
                        create_defaults={
                            'ocd_organization': uuid,
                            'name': row[4],
                            #'classification': row[7],
                            'public_office': PublicOffice.objects.get(ocd_organization=row[5].split('/')[1]),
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
