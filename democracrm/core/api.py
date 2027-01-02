"""The public, read-only REST API, at /api/v1/.

Records are named by outside IDs that don't change: Bioguide IDs for members
and Census codes for districts. Anything that could hold private people, such
as contacts added by hand, stays out.
"""

from datetime import date

from django.contrib.contenttypes.models import ContentType
from django.contrib.gis.geos import Point
from django.db.models import OuterRef, Subquery
from ninja import Field, NinjaAPI, Schema
from ninja.errors import HttpError
from ninja.pagination import paginate
from ninja.throttling import AnonRateThrottle

from core.models import Boundary, Contact, ExternalIdentifier, Person
from lobbying.bills import find_bills, get_bill
from lobbying.congress import current_congress, house_loaded, seats, seats_for_point
from lobbying.models import (
    LegislativeCommitteeRole,
    LegislativeSession,
    PoliticalSubdivision,
    PublicOfficial,
)

CHAMBERS = {'US House of Representatives': 'house', 'US Senate': 'senate'}
SHAPES = ('geom', 'geom_simplified')

api = NinjaAPI(
    title='Democrobot API',
    version='1',
    description='Who represents each place in the US Congress.',
    docs_url=None,  # Its page needs inline scripts, which our security policy blocks
    throttle=[AnonRateThrottle('120/m')],
)


class State(Schema):
    code: str
    name: str


class Member(Schema):
    bioguide: str
    name: str
    party: str | None
    chamber: str
    state: str | None
    district: str | None = Field(description='Census code, such as 3909 for Ohio’s 9th. Empty for senators.')
    seat: str
    term_start: date
    term_end: date
    photo_url: str


class Term(Schema):
    seat: str
    chamber: str
    party: str | None
    start: date
    end: date


class Office(Schema):
    name: str
    building: str
    street: str
    suite: str
    city: str
    state: str
    zip_code: str
    phone: str
    fax: str
    hours: str
    latitude: float | None
    longitude: float | None


class Committee(Schema):
    name: str
    parent: str | None
    title: str


class MemberDetail(Schema):
    bioguide: str
    name: str
    first_name: str
    last_name: str
    party: str | None
    birth_date: date | None
    photo_url: str
    website: str
    contact_form: str
    biography: str
    biography_source: str
    biography_date: date | None
    terms: list[Term]
    offices: list[Office]
    committees: list[Committee]
    updated: date | None


class Backer(Schema):
    bioguide: str
    name: str
    party: str | None


class Bill(Schema):
    id: str = Field(description='Congress, type and number, such as 119/hr/1')
    name: str
    title: str
    status: str
    expired: bool
    introduced: date
    topic: str
    law_number: str
    sponsor: str | None
    url: str


class Action(Schema):
    date: date
    text: str


class BillDetail(Bill):
    summary: str
    sponsors: list[Backer]
    cosponsors: list[Backer]
    committees: list[str]
    actions: list[Action]


class District(Schema):
    code: str
    name: str
    state: str
    members: list[Member]
    vacant: bool


class Seats(Schema):
    chamber: str
    name: str
    members: list[Member]
    vacancies: int


class Place(Schema):
    latitude: float = Field(ge=-90, le=90)
    longitude: float = Field(ge=-180, le=180)


def _outside_id(model, scheme, owner):
    """The ID of a record's owner in someone else's scheme, as a subquery."""
    return Subquery(
        ExternalIdentifier.objects.filter(
            content_type=ContentType.objects.get_for_model(model), scheme=scheme, object_id=OuterRef(owner)
        ).values('value')[:1]
    )


def _officials():
    seat = 'position__political_subdivision'
    return (
        PublicOfficial.objects.filter(position__public_office__name__in=CHAMBERS)
        .select_related('person', 'political_party', 'position__public_office', f'{seat}__boundary')
        .defer(*(f'{seat}__boundary__{shape}' for shape in SHAPES))
        .annotate(
            bioguide=_outside_id(Person, ExternalIdentifier.BIOGUIDE, 'person'),
            district=_outside_id(
                PoliticalSubdivision, ExternalIdentifier.CENSUS_DISTRICT, 'position__political_subdivision'
            ),
        )
        .exclude(bioguide=None)
    )


def _party(official):
    return official.political_party.name if official.political_party else None


def _member(official):
    boundary = official.position.political_subdivision.boundary
    return {
        'bioguide': official.bioguide,
        'name': str(official.person),
        'party': _party(official),
        'chamber': CHAMBERS[official.position.public_office.name],
        'state': boundary.stusps if boundary else None,
        'district': official.district,
        'seat': official.position.name,
        'term_start': official.service_start,
        'term_end': official.service_end,
        'photo_url': official.official_profile_photo_url,
    }


def _members(seat_list):
    """Describe everyone in these seats with one query. Returns them by term."""
    terms = [official.pk for seat in seat_list for official in seat.holders]
    return {official.pk: _member(official) for official in _officials().filter(pk__in=terms)}


def _session(number):
    number = number or current_congress()
    session = LegislativeSession.objects.filter(
        governing_body__name='United States Congress', session_id=str(number)
    ).first()
    if not session:
        raise HttpError(404, f'We have no data for Congress {number}.')
    return session


@api.get('/states', response=list[State], summary='States and territories')
def states(request):
    found = Boundary.objects.filter(level__in=['state', 'territory']).exclude(stusps=None)
    return [{'code': code, 'name': name} for code, name in found.order_by('name').values_list('stusps', 'name')]


@api.get('/states/{code}/districts', response=list[District], summary='House districts in a state, with who holds them')
def districts(request, code: str, congress: int | None = None):
    session = _session(congress)
    links = list(
        session.subdivisionboundary_set.filter(
            boundary__parent__stusps=code.upper(), political_subdivision__public_office__name='US House of Representatives'
        )
        .select_related('political_subdivision', 'boundary')
        .defer(*(f'boundary__{shape}' for shape in SHAPES))
        .order_by('boundary__geoid')
    )
    if not links:
        raise HttpError(404, 'We have no districts for that state and Congress.')
    found = seats([link.political_subdivision for link in links], session)
    if found is None:
        raise HttpError(404, f'We don’t have the members of Congress {session.session_id} yet.')
    members = _members(found)
    return [
        {
            'code': link.boundary.geoid,
            'name': link.boundary.namelsad or link.boundary.name,
            'state': code.upper(),
            'members': [members[official.pk] for official in seat.holders],
            'vacant': bool(seat.vacancies),
        }
        for link, seat in zip(links, found)
    ]


@api.get('/members', response=list[Member], summary='Everyone who has served in a Congress')
@paginate
def members(request, congress: int | None = None, state: str | None = None, chamber: str | None = None):
    session = _session(congress)
    serving = _officials().filter(service_start__lt=session.end_date, service_end__gt=session.start_date)
    if not house_loaded(serving):
        raise HttpError(404, f'We don’t have the members of Congress {session.session_id} yet.')
    if state:
        serving = serving.filter(position__political_subdivision__boundary__stusps=state.upper())
    if chamber:
        names = [name for name, short in CHAMBERS.items() if short == chamber]
        if not names:
            raise HttpError(400, 'chamber must be house or senate.')
        serving = serving.filter(position__public_office__name__in=names)
    return [
        _member(official)
        for official in serving.order_by('person__last_name', 'person__first_name', 'service_start', 'pk')
    ]


@api.get('/members/{bioguide}', response=MemberDetail, summary='One member: terms, offices and committees')
def member(request, bioguide: str):
    terms = list(_officials().filter(bioguide=bioguide.upper()).order_by('-service_start'))
    if not terms:
        raise HttpError(404, 'We have no member with that Bioguide ID.')
    today = date.today()
    latest = next((term for term in terms if term.service_start <= today), terms[0])
    contacts = list(latest.contacts.filter(pk__in=Contact.official()).prefetch_related('site').order_by('pk'))
    roles = LegislativeCommitteeRole.objects.filter(public_official=latest, service_end=None)
    return {
        'bioguide': latest.bioguide,
        'name': str(latest.person),
        'first_name': latest.person.first_name,
        'last_name': latest.person.last_name,
        'party': _party(latest),
        'birth_date': latest.person.birth_date,
        'photo_url': latest.official_profile_photo_url,
        'website': latest.official_profile_url,
        'contact_form': next((contact.url for contact in contacts if contact.url), ''),
        'biography': latest.person.biography,
        'biography_source': latest.person.biography_url,
        'biography_date': latest.person.biography_date,
        'terms': [
            {
                'seat': term.position.name,
                'chamber': CHAMBERS[term.position.public_office.name],
                'party': _party(term),
                'start': term.service_start,
                'end': term.service_end,
            }
            for term in terms
        ],
        'offices': [
            {
                'name': contact.title,
                'building': site.description,
                'street': site.physical_street_name,
                'suite': site.physical_unit_number,
                'city': site.physical_city,
                'state': site.physical_state,
                'zip_code': site.physical_zip_code,
                'phone': contact.work_phone,
                'fax': contact.work_fax,
                'hours': site.notes,
                'latitude': site.physical_latitude,
                'longitude': site.physical_longitude,
            }
            for contact in contacts for site in contact.site.all()
        ],
        'committees': [
            {
                'name': role.committee.name,
                'parent': role.committee.parent.name if role.committee.parent else None,
                'title': role.leadership_title,
            }
            for role in roles.select_related('committee__parent').order_by('committee__name')
        ],
        'updated': latest.source_fetched_at.date() if latest.source_fetched_at else None,
    }


def _bill(bill):
    return {
        'id': bill.congress_id(),
        'name': bill.name(),
        'title': bill.title,
        'status': bill.status,
        'expired': bill.has_expired(),
        'introduced': bill.introduced_on,
        'topic': bill.policy_area,
        'law_number': bill.law_number,
        'sponsor': str(bill.sponsor) if bill.sponsor else None,
        'url': bill.url,
    }


@api.get('/bills', response=list[Bill], summary='Bills and resolutions, newest first')
@paginate
def bills(request, q: str = '', topic: str = '', status: str = '', sponsor: str = '', congress: int | None = None):
    if sponsor:
        person = ExternalIdentifier.objects.find(Person, ExternalIdentifier.BIOGUIDE, sponsor.upper())
        if not person:
            raise HttpError(404, 'We have no member with that Bioguide ID.')
        sponsor = person.pk
    return _Listed(find_bills(q=q, topic=topic, status=status, sponsor=sponsor, congress=congress or ''), _bill)


class _Listed:
    """Describes only the records on the page that was asked for."""

    def __init__(self, records, describe):
        self.records, self.describe = records, describe

    def __getitem__(self, part):
        return [self.describe(record) for record in self.records[part]]

    def __len__(self):
        return self.records.count()


@api.get('/bills/{congress}/{code}/{number}', response=BillDetail, summary='One bill, with its backers and history')
def bill(request, congress: int, code: str, number: int):
    found = get_bill(congress, code, number)
    if not found:
        raise HttpError(404, 'We have no such bill.')
    backers = _officials()
    return _bill(found) | {
        'summary': found.description,
        'sponsors': [_backer(official) for official in backers.filter(pk=found.sponsor_id)],
        'cosponsors': [
            _backer(official)
            for official in backers.filter(co_sponsoring=found).order_by('person__last_name', 'person__first_name')
        ],
        'committees': list(found.committees.order_by('name').values_list('name', flat=True)),
        'actions': [
            {'date': day, 'text': text}
            for day, text in found.legislationaction_set.order_by('-order').values_list('acted_on', 'description')
        ],
    }


def _backer(official):
    return {'bioguide': official.bioguide, 'name': str(official.person), 'party': _party(official)}


@api.post('/lookup', response=list[Seats], summary='Who represents a location')
def lookup(request, place: Place):
    """This is a POST so that locations stay out of web addresses and server logs. They aren't saved."""
    found = seats_for_point(Point(place.longitude, place.latitude, srid=4326))
    if found is None:
        raise HttpError(404, 'That location isn’t in a district we have members for.')
    members = _members(found)
    return [
        {
            'chamber': CHAMBERS[seat.subdivision.public_office.name],
            'name': seat.subdivision.name,
            'members': [members[official.pk] for official in seat.holders],
            'vacancies': seat.vacancies,
        }
        for seat in found
    ]
