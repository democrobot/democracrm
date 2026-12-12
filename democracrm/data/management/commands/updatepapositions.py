from django.db import connections

from django.contrib.gis.db.models import Q
from django.core.management.base import BaseCommand, CommandError

from lobbying.models import (
    PublicOffice,
    PoliticalSubdivision,
    PublicOfficial,
    PublicOfficialPosition
)

class Command(BaseCommand):
    help = 'Checks for updates to PA people records from Plural bulk data'

    # def add_arguments(self, parser):
    #     parser.add_argument('office', nargs='+', type=str)
    #     parser.add_argument('data_file', nargs='+', type=str)

    def handle(self, *args, **options):
        total_created = 0
        total_updated = 0
        with connections["datalake"].cursor() as cursor:
            
            # Get all existing positions from the model and report how many there are
            positions = PublicOfficialPosition.objects.all()
            print(f'There are {positions.count()} positions currently in the model')

            # Get all positions in the datalake and report how many there are
            cursor.execute("select * from public.pa_legislative_districts")
            rows = cursor.fetchall()
            print(f'There are {len(rows)} PA public official positions currently in the table')

            # Check which existing positions are already in the list
            for row in rows:
                obj, created = PublicOfficialPosition.objects.update_or_create(
                    geoidfq=row[2],
                    defaults={
                        'geoid': row[1],
                        'chamber': row[3],
                        'level': Boundary.LEVEL_CHOICES[3][0] if row[3] == 'Senate' else Boundary.LEVEL_CHOICES[4][0],
                        'name': row[4],
                        'namelsad': row[4],
                        'lsy': row[5],
                        'geom': row[6],
                        'parent': pennsylvania,
                    },
                    create_defaults={
                        'geoid': row[1],
                        'geoidfq': row[2],
                        'chamber': row[3],
                        'level': Boundary.LEVEL_CHOICES[3][0] if row[3] == 'Senate' else Boundary.LEVEL_CHOICES[4][0],
                        'name': row[4],
                        'namelsad': row[4],
                        'lsy': row[5],
                        'geom': row[6],
                        'parent': pennsylvania,
                    },
                )
                print(type(obj.name))
                if created:
                    total_created += 1
                else:
                    total_updated += 2

        
        print(f'{total_updated} boundaries updated, {total_created} boundaries created')

        if office == 'PA State House':
            print('Loading records for PA State House')
            try:
                public_office = PublicOffice.objects.get(name='PA State House')
            except PublicOffice.DoesNotExist:
                print('Public office not found!')
            with open(data_file, "r") as csv_file:
                data = list(csv.reader(csv_file, delimiter=","))
                for row in data[1:]:
                    public_official = {}
                    public_official['district'] = int(row[1])
                    public_official['first_name'] = row[2][:-3] if '.' in row[2] else row[2]
                    public_official['middle_name'] = row[2][-2] if '.' in row[2] else ''
                    public_official['last_name'] = row[3]
                    public_official['political_party'] = row[4]
                    public_official['is_leadership'] = True if int(row[7]) == 1 else False
                    public_official['leadership_title'] = row[8]
                    public_official['official_profile_url'] = row[9]
                    public_official['official_profile_thumbnail_url'] = row[10]
                    public_official['official_profile_photo_url'] = row[11]
                    public_official['description'] = row[16]
                    public_official['is_seeking_reelection'] = True if row[17] == 'Yes' else False
                    public_official['notes'] = f"""
                        Gift Ban Support: {row[19]}
                        Dem. Challenger: {row[18]}
                        Dem. Gift Ban Support: {row[23]}
                        Rep. Challenger: {row[21]}
                        Rep. Gift Ban Support: {row[24]}
                        Other Challenger: {row[22]}
                        Other Gift Ban Support: {row[25]}
                        Re-election District: {row[27]}"""

                    PublicOfficial.objects.get_or_create(
                        first_name=public_official['first_name'],
                        middle_name=public_official['middle_name'],
                        last_name=public_official['last_name'],
                        public_office=public_office,
                        political_subdivision=PoliticalSubdivision.objects.get(
                            Q(public_office=public_office),
                            Q(district=public_official['district'])
                        ),
                        description=public_official['description'],
                        is_leadership=public_official['is_leadership'],
                        leadership_title=public_official['leadership_title'],
                        is_seeking_reelection=public_official['is_seeking_reelection'],
                        political_party=PoliticalParty.objects.get(name=public_official['political_party']),
                        official_profile_url=public_official['official_profile_url'],
                        official_profile_thumbnail_url=public_official['official_profile_thumbnail_url'],
                        official_profile_photo_url=public_official['official_profile_photo_url'],
                        notes=public_official['notes']
                    )

        elif office == 'PA State Senate':
            print('Loading records for PA State Senate')
            try:
                public_office = PublicOffice.objects.get(name='PA State Senate')
            except PublicOffice.DoesNotExist:
                print('Public office not found!')
            with open(data_file, "r") as json_file:
                data = json.load(json_file)
                for row in data:
                    senator = {}
                    senator['district'] = int(row['old_district'])
                    senator['first_name'] = row['name'][1][:-3] if '.' in row['name'][1] else row['name'][1]
                    senator['middle_name'] = row['name'][1][-2] if '.' in row['name'][1] else ''
                    senator['last_name'] = row['name'][0]
                    senator['public_office'] = public_office
                    senator['political_subdivision'] = PoliticalSubdivision.objects.get(
                        public_office=public_office,
                        district=int(row['old_district'])
                    )
                    senator['is_seeking_reelection'] = True
                    if row.get('party_affiliation', '') in ('Democratic', 'Republican'):
                        senator['political_party'] = PoliticalParty.objects.get(name=row['party_affiliation'])
                    else:
                        senator['political_party'] = PoliticalParty.objects.get(name='Independent')
                    senator['official_profile_url'] = row['bio_url']
                    senator['official_profile_thumbnail_url'] = row['photo_thumb_url']
                    senator['official_profile_photo_url'] = row['photo_url']

                    PublicOfficial.objects.get_or_create(
                        first_name=senator['first_name'],
                        middle_name=senator['middle_name'],
                        last_name=senator['last_name'],
                        public_office=senator['public_office'],
                        political_subdivision=PoliticalSubdivision.objects.get(
                            Q(public_office=senator['public_office']),
                            Q(district=senator['district'])
                        ),
                        is_seeking_reelection=senator['is_seeking_reelection'],
                        political_party=senator['political_party'],
                        official_profile_url=senator['official_profile_url'],
                        official_profile_thumbnail_url=senator['official_profile_thumbnail_url'],
                        official_profile_photo_url=senator['official_profile_photo_url'],
                    )

        else:
            print('Office not recognized.')

        end_time = timezone.now()
        self.stdout.write(
            self.style.SUCCESS(
                f"Loading JSON took: {(end_time - start_time).total_seconds()} seconds."))
