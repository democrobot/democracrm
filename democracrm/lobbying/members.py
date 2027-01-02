"""Load members of Congress, their terms, offices, photos and committees.

The source is the public-domain congress-legislators project, which volunteers
keep in step with the House and Senate.
"""

import re
from concurrent.futures import ThreadPoolExecutor
from datetime import date

import requests
from django.db import transaction
from django.utils import timezone

from core.models import Boundary, Contact, ExternalIdentifier, Person, Site
from lobbying import biographies
from lobbying.congress import congress_start, house, senate
from lobbying.models import (
    LegislativeCommittee,
    LegislativeCommitteeRole,
    PoliticalParty,
    PoliticalSubdivision,
    PublicOfficial,
    PublicOfficialPosition,
)

SOURCE_URL = 'https://unitedstates.github.io/congress-legislators'
FILES = (
    'legislators-current',
    'legislators-historical',
    'legislators-district-offices',
    'committees-current',
    'committee-membership-current',
)
# Public-domain portraits from the Government Publishing Office, by Bioguide ID
PHOTO_URL = 'https://unitedstates.github.io/images/congress/225x275/{}.jpg'
# Members who left before this Congress aren't loaded. Everyone else gets their full history.
FIRST_CONGRESS = 119
# Fewer than this means the file is cut short or has changed shape.
MINIMUM_MEMBERS = 500

NOT_VOTING = {'AS', 'DC', 'GU', 'MP', 'PR', 'VI'}
PARTIES = {
    'Democrat': ('Democratic', 'DEM', 'D'),
    'Republican': ('Republican', 'REP', 'R'),
    'Independent': ('Independent', 'IND', 'I'),
}
ROLE_TYPES = {
    'chairman': 'chair',
    'chairwoman': 'chair',
    'chair': 'chair',
    'cochairman': 'chair',
    'vice chairman': 'vice-chair',
    'vice chairwoman': 'vice-chair',
    'vice chair': 'vice-chair',
    'ex officio': 'ex-officio',
}


class MemberImportProblem(Exception):
    """The data doesn't hold what it should, so nothing was saved."""


def fetch_members():
    """Download the files. Returns their contents by name."""
    data = {}
    for name in FILES:
        response = requests.get(f'{SOURCE_URL}/{name}.json', timeout=60)
        response.raise_for_status()
        data[name] = response.json()
    everyone = [record for record in _records(data) if _served_recently(record)]
    data['biographies'] = biographies.fetch_biographies()
    data['photos'] = find_photos([record['id']['bioguide'] for record in everyone])
    return data


def find_photos(bioguides):
    """Return the IDs of the members who have a photo."""
    with requests.Session() as web, ThreadPoolExecutor(8) as pool:
        found = list(pool.map(lambda bioguide: _has_photo(web, bioguide), bioguides))
    return {bioguide for bioguide, has_photo in zip(bioguides, found) if has_photo}


def _has_photo(web, bioguide):
    response = web.head(PHOTO_URL.format(bioguide), timeout=60)
    if response.status_code == 404:
        return False
    response.raise_for_status()
    return True


def _records(data):
    return data['legislators-current'] + data['legislators-historical']


def _served_recently(record):
    return date.fromisoformat(record['terms'][-1]['end']) > congress_start(FIRST_CONGRESS)


@transaction.atomic
def load_members(data, today=None):
    """Save everything, or nothing if any of it doesn't fit. Returns counts."""
    today = today or date.today()
    if len(data['legislators-current']) < MINIMUM_MEMBERS:
        raise MemberImportProblem(f'Only {len(data["legislators-current"])} current members in the file')
    importer = _Importer(today, data['photos'])
    everyone = [record for record in _records(data) if _served_recently(record)]
    for record in everyone:
        importer.load_member(record)
    found = biographies.match_biographies(data['biographies'], everyone)
    importer.load_biographies(found)
    importer.update_seats()
    offices = importer.load_offices(data['legislators-current'], data['legislators-district-offices'])
    roles = importer.load_committees(data['committees-current'], data['committee-membership-current'])
    return {
        'people': importer.people,
        'terms': importer.terms,
        'photos': importer.photo_count,
        'offices': offices,
        'biographies': len(found),
        'committees': len(importer.committees),
        'committee roles': roles,
    }


class _Importer:
    def __init__(self, today, photos):
        self.today = today
        self.photos = photos
        self.now = timezone.now()
        self.house, self.senate = house(), senate()
        self.since = congress_start(FIRST_CONGRESS)
        self.states = {
            state.stusps: state
            for state in Boundary.objects.filter(level__in=['state', 'territory']).defer('geom', 'geom_simplified')
        }
        self.districts = {
            identifier.value: identifier.content_object
            for identifier in ExternalIdentifier.objects.filter(
                scheme=ExternalIdentifier.CENSUS_DISTRICT
            ).prefetch_related('content_object')
        }
        self.parties = {}
        self.positions = {}
        self.committees = {}
        self.people = self.terms = self.photo_count = 0

    def load_member(self, record):
        terms, name, ids = record['terms'], record['name'], record['id']
        photo = PHOTO_URL.format(ids['bioguide']) if ids['bioguide'] in self.photos else ''
        fields = {
            'first_name': name['first'],
            'middle_name': name.get('middle', ''),
            'last_name': name['last'],
            'suffix_name': name.get('suffix', ''),
            'display_name': name.get('official_full', ''),
            'sex': {'F': 'female', 'M': 'male'}.get(record['bio'].get('gender'), ''),
            'birth_date': record['bio'].get('birthday'),
            'political_party': self.party(terms[-1]['party']),
            'source_url': f'https://bioguide.congress.gov/search/bio/{ids["bioguide"]}',
            'source_fetched_at': self.now,
        }
        person = ExternalIdentifier.objects.find(Person, ExternalIdentifier.BIOGUIDE, ids['bioguide'])
        if person:
            Person.objects.filter(pk=person.pk).update(updated_on=self.now, **fields)
        else:
            person = Person.objects.create(**fields)
        for scheme in (ExternalIdentifier.BIOGUIDE, ExternalIdentifier.LIS):
            if scheme in ids:
                person.identifiers.get_or_create(scheme=scheme, value=ids[scheme])
        for term in terms:
            PublicOfficial.objects.update_or_create(
                person=person,
                position=self.position(term),
                service_start=term['start'],
                defaults={
                    'service_end': term['end'],
                    'political_party': self.party(term['party']),
                    'official_profile_url': term.get('url', ''),
                    'official_profile_photo_url': photo,
                    'source_url': f'{SOURCE_URL}/',
                    'source_fetched_at': self.now,
                },
            )
            self.terms += 1
        self.people += 1
        self.photo_count += bool(photo)

    def load_biographies(self, found):
        """Save the biographies. Anyone not in this edition keeps the one they have."""
        for bioguide, biography in found.items():
            person = ExternalIdentifier.objects.find(Person, ExternalIdentifier.BIOGUIDE, bioguide)
            Person.objects.filter(pk=person.pk).update(
                biography=biography, biography_url=biographies.DETAILS_URL, biography_date=biographies.EDITION
            )

    def party(self, name):
        if name not in self.parties:
            full, abbreviation, initial = PARTIES.get(name, (name, name.upper(), name[0]))
            self.parties[name] = PoliticalParty.objects.get_or_create(
                abbreviation=abbreviation, level='national', defaults={'name': full, 'initial': initial}
            )[0]
        return self.parties[name]

    def position(self, term):
        """The seat a term is for, which lasts from one holder to the next."""
        state = self.states.get(term['state'])
        if not state:
            raise MemberImportProblem(f'No boundary for {term["state"]}. Run importdistricts first.')
        if term['type'] == 'sen':
            key = (state.geoid, term['class'])
            name = f'US Senator for {state.name}, class {term["class"]}'
            office = self.senate
        else:
            code = '98' if term['state'] in NOT_VOTING else f'{term["district"]:02}'
            key = state.geoid + code
            office = self.house
        if key not in self.positions:
            if office == self.senate:
                subdivision = PoliticalSubdivision.objects.get_or_create(
                    public_office=office, boundary=state, defaults={'name': state.name, 'seats': 2}
                )[0]
            else:
                subdivision = self.districts.get(key)
                if not subdivision:
                    if date.fromisoformat(term['end']) > self.since:
                        raise MemberImportProblem(f'No district {key}. Run importdistricts first.')
                    subdivision = self.old_district(state, key)
                name = f'US Representative for {subdivision.name}'
            self.positions[key] = PublicOfficialPosition.objects.get_or_create(
                public_office=office, political_subdivision=subdivision, name=name
            )[0]
        return self.positions[key]

    def old_district(self, state, key):
        """A district that a state no longer has, such as California's 53rd. It has no map."""
        code = key[2:]
        name = f'{state.name} Congressional District {"(at Large)" if code == "00" else int(code)}'
        district = PoliticalSubdivision.objects.create(
            public_office=self.house, name=name, district=int(code) or None
        )
        ExternalIdentifier.objects.create(
            content_object=district, scheme=ExternalIdentifier.CENSUS_DISTRICT, value=key
        )
        self.districts[key] = district
        return district

    def load_offices(self, records, district_offices):
        """Attach each sitting member's offices to their newest term. Returns how many."""
        by_member = {entry['id']['bioguide']: entry['offices'] for entry in district_offices}
        scheme = ExternalIdentifier.CONGRESS_OFFICE
        known = {
            identifier.value: identifier.content_object
            for identifier in ExternalIdentifier.objects.filter(scheme=scheme).prefetch_related('content_object')
        }
        links = Contact.publicofficial_set.through
        current = []
        for record in records:
            bioguide = record['id']['bioguide']
            officials = PublicOfficial.objects.filter(
                person__identifiers__scheme=ExternalIdentifier.BIOGUIDE, person__identifiers__value=bioguide
            ).select_related('person').order_by('-service_start')
            official = officials.filter(service_start__lte=self.today).first() or officials.first()
            offices = [_washington_office(bioguide, record['terms'][-1]), *by_member.get(bioguide, [])]
            for office in filter(None, offices):
                contact = self.office(known, office, official.person)
                current.append(links(publicofficial=official, contact=contact))
        # Only links this import made are replaced. Contacts added by hand stay.
        links.objects.filter(contact__in=[contact.pk for contact in known.values()]).delete()
        links.objects.bulk_create(current)
        return len(current)

    def office(self, known, office, person):
        place = {
            'name': f'{office["city"]}, {office["state"]}',
            'description': office.get('building', ''),
            'has_physical_address': True,
            'physical_street_name': office.get('address', ''),
            'physical_unit_number': office.get('suite', ''),
            'physical_city': office['city'],
            'physical_state': office['state'],
            'physical_zip_code': office.get('zip', ''),
            'physical_latitude': office.get('latitude'),
            'physical_longitude': office.get('longitude'),
            'notes': office.get('hours', ''),
        }
        details = {
            'person': person,
            'first_name': person.first_name,
            'last_name': person.last_name,
            'title': f'{office["city"]} office',
            'work_phone': office.get('phone', ''),
            'work_fax': office.get('fax', ''),
            'url': office.get('contact_form', ''),
        }
        contact = known.get(office['id'])
        if contact:
            contact.site.update(updated_on=self.now, **place)
            Contact.objects.filter(pk=contact.pk).update(updated_on=self.now, **details)
        else:
            contact = Contact.objects.create(**details)
            contact.site.add(Site.objects.create(**place))
            ExternalIdentifier.objects.create(
                content_object=contact, scheme=ExternalIdentifier.CONGRESS_OFFICE, value=office['id']
            )
            known[office['id']] = contact
        return contact

    def update_seats(self):
        """Point each seat at whoever holds it today, or at nobody if it's vacant."""
        for position in PublicOfficialPosition.objects.filter(public_office__in=[self.house, self.senate]):
            holder = PublicOfficial.objects.filter(
                position=position, service_start__lte=self.today, service_end__gt=self.today
            ).order_by('-service_start').first()
            if position.public_official != holder:
                position.public_official = holder
                position.save()

    def load_committees(self, committees, membership):
        offices = {'house': self.house, 'senate': self.senate, 'joint': None}
        for committee in committees:
            office = offices[committee['type']]
            parent = self.committee(committee['thomas_id'] + '00', committee['name'], office, committee.get('url'))
            for sub in committee.get('subcommittees', []):
                self.committee(
                    committee['thomas_id'] + sub['thomas_id'], sub['name'], office, committee.get('url'), parent
                )
        # The newest term of each member, for matching the committee lists
        officials = {
            bioguide: PublicOfficial.objects.filter(
                person__identifiers__scheme=ExternalIdentifier.BIOGUIDE,
                person__identifiers__value=bioguide,
                service_start__lte=self.today,
            ).order_by('-service_start').first()
            for bioguide in {member['bioguide'] for members in membership.values() for member in members}
        }
        seen = []
        for code, members in membership.items():
            committee = self.committees[(code if len(code) > 4 else code + '00').lower()]
            for member in members:
                official = officials[member['bioguide']]
                if not official:
                    raise MemberImportProblem(f'{member["name"]} is on a committee but has no term')
                title = member.get('title', '')
                role, _ = LegislativeCommitteeRole.objects.update_or_create(
                    committee=committee,
                    public_official=official,
                    service_end=None,
                    defaults={
                        'type': ROLE_TYPES.get(title.lower(), 'member'),
                        'leadership_title': title,
                        'is_leadership': bool(title) and title != 'Ex Officio',
                        'source_url': committee.source_url,
                        'source_fetched_at': self.now,
                    },
                )
                seen.append(role.pk)
        # The source lists only today's members, so anyone missing has left.
        LegislativeCommitteeRole.objects.filter(
            committee__in=self.committees.values(), service_end=None
        ).exclude(pk__in=seen).update(service_end=self.today)
        return len(seen)

    def committee(self, code, name, office, url, parent=None):
        code = code.lower()
        fields = {
            'name': name,
            'public_office': office,
            'parent': parent,
            'source_url': url or '',
            'source_fetched_at': self.now,
        }
        committee = ExternalIdentifier.objects.find(
            LegislativeCommittee, ExternalIdentifier.CONGRESS_COMMITTEE, code
        )
        if committee:
            for field, value in fields.items():
                setattr(committee, field, value)
            committee.save()
        else:
            committee = LegislativeCommittee.objects.create(**fields)
            committee.identifiers.create(scheme=ExternalIdentifier.CONGRESS_COMMITTEE, value=code)
        self.committees[code] = committee
        return committee


def _washington_office(bioguide, term):
    """The member's office on Capitol Hill, in the same form as their district offices."""
    if not term.get('office'):
        return None
    zip_code = re.search(r'\d{5}(-\d{4})?$', term.get('address', ''))
    return {
        'id': f'{bioguide}-washington-dc',
        'address': term['office'],
        'city': 'Washington',
        'state': 'DC',
        'zip': zip_code[0] if zip_code else '',
        'phone': term.get('phone', ''),
        'fax': term.get('fax', ''),
        'contact_form': term.get('contact_form', ''),
    }
