from django.db import connections
from django.core.management.base import BaseCommand, CommandError

from lobbying.models import Legislation, LegislativeSession, PublicOffice

class Command(BaseCommand):
    help = 'Checks for updates to PA public offices from data lake'

    # def add_arguments(self, parser):
    #     parser.add_argument('office', nargs='+', type=str)
    #     parser.add_argument('data_file', nargs='+', type=str)

    def handle(self, *args, **options):
        total_created = 0
        total_updated = 0
        with connections["datalake"].cursor() as cursor:
            
            bills = Legislation.objects.all()
            print(f'There are {bills.count()} records currently in the model')

            cursor.execute("select * from staging.pa_monthly_bills")

            rows = cursor.fetchall()
            print(f'There are {len(rows)} records currently in the table')

            count = 0
            session_matches = 0
            for row in rows:
                
                uuid = row[0].split('/')[1]
                number = row[1]
                title = row[2]

                if row[3][2:-2] == 'bill':
                    bill_type = Legislation.Type.BILL
                elif row[3][2:-2] == 'resolution':
                    bill_type = Legislation.Type.SIMPLE_RESOLUTION

                try:
                    session = LegislativeSession.objects.get(short_code=row[5])
                    session_matches += 1
                except:
                    print(f'{row[5]} not matching')
                    session = None

                if row[7] == 'upper':
                    public_office = PublicOffice.objects.get(name='PA State Senate')
                elif row[7] == 'lower':
                    public_office = PublicOffice.objects.get(name='PA State House')
                count += 1

                obj, created = Legislation.objects.update_or_create(
                    ocd_bill=uuid,
                    defaults={
                        'number': number,
                        'title': title,
                        'type':  bill_type,
                        'legislative_session': session,
                        'public_office': public_office,
                    },
                    create_defaults={
                        'ocd_bill': uuid,
                        'number': number,
                        'title': title,
                        'type':  bill_type,
                        'legislative_session': session,
                        'public_office': public_office,
                    },
                )
                print(type(obj.title))
                if created:
                    total_created += 1
                else:
                    total_updated += 1

            print(count)
            print(f'{total_updated} records updated, {total_created} records created')
