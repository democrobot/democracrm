"""Load members of Congress, their terms and their committees.

The source is the public-domain congress-legislators project, which volunteers
keep in step with the House and Senate.
"""

from datetime import date

import requests
from django.db import transaction
from django.utils import timezone

from core.models import Boundary, ExternalIdentifier, Person
from lobbying.congress import congress_session, house, senate
from lobbying.models import (
    LegislativeCommittee,
    LegislativeCommitteeRole,
    PoliticalParty,
    PoliticalSubdivision,
    PublicOfficial,
    PublicOfficialPosition,
)

SOURCE_URL = 'https://unitedstates.github.io/congress-legislators'
FILES = ('legislators-current', 'legislators-historical', 'committees-current', 'committee-membership-current')
# Members who left before this Congress aren't loaded.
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
    """Download the four files. Returns their contents by name."""
    data = {}
    for name in FILES:
        response = requests.get(f'{SOURCE_URL}/{name}.json', timeout=60)
        response.raise_for_status()
        data[name] = response.json()
    return data


@transaction.atomic
def load_members(data, today=None):
    """Save everything, or nothing if any of it doesn't fit. Returns counts."""
    today = today or date.today()
    if len(data['legislators-current']) < MINIMUM_MEMBERS:
        raise MemberImportProblem(f'Only {len(data["legislators-current"])} current members in the file')
    importer = _Importer(today)
    for record in data['legislators-current'] + data['legislators-historical']:
        importer.load_member(record)
    importer.update_seats()
    roles = importer.load_committees(data['committees-current'], data['committee-membership-current'])
    return {
        'people': importer.people,
        'terms': importer.terms,
        'committees': len(importer.committees),
        'committee roles': roles,
    }


class _Importer:
    def __init__(self, today):
        self.today = today
        self.now = timezone.now()
        self.house, self.senate = house(), senate()
        self.since = congress_session(FIRST_CONGRESS).start_date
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
        self.people = self.terms = 0

    def load_member(self, record):
        terms = [
            term for term in record['terms'] if date.fromisoformat(term['end']) > self.since
        ]
        if not terms:
            return
        name, ids = record['name'], record['id']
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
                    'source_url': f'{SOURCE_URL}/',
                    'source_fetched_at': self.now,
                },
            )
            self.terms += 1
        self.people += 1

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
                    raise MemberImportProblem(f'No district {key}. Run importdistricts first.')
                name = f'US Representative for {subdivision.name}'
            self.positions[key] = PublicOfficialPosition.objects.get_or_create(
                public_office=office, political_subdivision=subdivision, name=name
            )[0]
        return self.positions[key]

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
