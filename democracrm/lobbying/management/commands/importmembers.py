import requests
from django.core.management.base import BaseCommand, CommandError

from lobbying.members import MemberImportProblem, fetch_members, load_members


class Command(BaseCommand):
    help = 'Load members of Congress, their terms and committees. Run importdistricts first.'

    def handle(self, *args, **options):
        try:
            counts = load_members(fetch_members())
        except (MemberImportProblem, requests.RequestException) as error:
            raise CommandError(str(error)) from error
        for name, count in counts.items():
            self.stdout.write(f'{count} {name}')
