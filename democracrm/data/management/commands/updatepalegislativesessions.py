from django.db import connections
from django.core.management.base import BaseCommand, CommandError

from lobbying.models import PublicOffice, LegislativeSession


class Command(BaseCommand):
    help = 'Checks for updates to PA state legislative records from US Census bulk data'

    # def add_arguments(self, parser):
    #     parser.add_argument('office', nargs='+', type=str)
    #     parser.add_argument('data_file', nargs='+', type=str)

    def handle(self, *args, **options):
        total_created = 0
        total_updated = 0
        with connections["datalake"].cursor() as cursor:
            
            # Get all existing sessions from the model and report how many there are
            sessions = LegislativeSession.objects.all()
            print(f'There are {sessions.count()} sessions currently in the model')

            # Get all sessions in the data lake import and report how many there are
            cursor.execute("select * from public.pa_legislative_sessions")

            rows = cursor.fetchall()
            print(f'There are {len(rows)} PA legislative sessions currently in the table')

            # Check which existing boundaries are already in the list
            pa_assembly = PublicOffice.objects.get(name='PA General Assembly')
            for row in rows:
                obj, created = LegislativeSession.objects.update_or_create(
                    session_id=row[0],
                    defaults={
                        'short_code': row[1],
                        'name': row[2],
                        'public_office': pa_assembly,
                        'start_date': row[4],
                        'end_date': row[5],
                    },
                    create_defaults={
                        'session_id': row[0],
                        'short_code': row[1],
                        'name': row[2],
                        'public_office': pa_assembly,
                        'start_date': row[4],
                        'end_date': row[5],
                    },
                )
                print(type(obj.name))
                if created:
                    total_created += 1
                else:
                    total_updated += 1

        
        print(f'{total_updated} sessions updated, {total_created} sessions created')
