import shutil
import tempfile

import requests
from django.core.management.base import BaseCommand, CommandError

from lobbying.districts import (
    CHAMBERS,
    DISTRICT_URLS,
    SHORELINE_URL,
    STATES_URL,
    ImportProblem,
    fetch,
    load_chamber,
    load_districts,
    load_states,
)


class Command(BaseCommand):
    help = 'Load states, congressional and state legislative districts from Census TIGER/Line files.'

    def add_arguments(self, parser):
        parser.add_argument(
            '--congress', type=int, action='append', choices=sorted(DISTRICT_URLS),
            help='Only this Congress (default: all)',
        )
        parser.add_argument(
            '--folder', help='Keep the downloads here and reuse them (default: delete them)'
        )

    def handle(self, *args, **options):
        folder = options['folder'] or tempfile.mkdtemp(prefix='census-')
        try:
            count = load_states(fetch(STATES_URL, folder), fetch(SHORELINE_URL, folder))
            self.stdout.write(f'{count} states and territories')
            for congress in options['congress'] or sorted(DISTRICT_URLS):
                count = load_districts(congress, fetch(DISTRICT_URLS[congress], folder))
                self.stdout.write(f'{congress}th Congress: {count} districts')
            newest = fetch(DISTRICT_URLS[max(DISTRICT_URLS)], folder)
            for level, layer, expected in CHAMBERS:
                count = load_chamber(level, layer, expected, newest)
                self.stdout.write(f'State legislatures, {layer.lower()}: {count} districts')
        except (ImportProblem, requests.RequestException) as error:
            raise CommandError(str(error)) from error
        finally:
            if not options['folder']:
                shutil.rmtree(folder, ignore_errors=True)
