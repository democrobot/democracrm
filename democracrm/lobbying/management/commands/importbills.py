import zipfile
from pathlib import Path

import requests
from django.core.management.base import BaseCommand, CommandError

from lobbying.bills import TYPES, BillImportProblem, fetch_bills, load_bills, read_bills


class Command(BaseCommand):
    help = 'Load the bills of a Congress and bring loaded ones up to date. Run importmembers first.'

    def add_arguments(self, parser):
        parser.add_argument('--congress', type=int, default=119)
        parser.add_argument('--folder', type=Path, help='Read <type>.zip files from here instead of downloading them')
        parser.add_argument('--all', action='store_true', help="Save every bill again, even if it hasn't changed")

    def handle(self, *args, congress, folder, **options):
        try:
            if folder:
                archives = ((code, zipfile.ZipFile(folder / f'{code}.zip')) for code in TYPES)
            else:
                archives = fetch_bills(congress)
            counts = load_bills(congress, read_bills(archives), everything=options['all'])
        except (BillImportProblem, OSError, zipfile.BadZipFile, requests.RequestException) as error:
            raise CommandError(str(error)) from error
        for name, count in counts.items():
            self.stdout.write(f'{count} {name}')
