"""The US Congress: its chambers, its sessions, and who holds each seat."""

from dataclasses import dataclass, field
from datetime import date, timedelta

from core.models import Boundary
from lobbying.models import GoverningBody, LegislativeSession, PoliticalSubdivision, PublicOffice, PublicOfficial

# A session with fewer House members than this hasn't been loaded yet, so its
# empty seats mean missing data and not vacancies.
LOADED_HOUSE = 400


def congress_body():
    body = GoverningBody.objects.filter(name='United States Congress').first()
    if not body:
        nation = Boundary.objects.filter(level='nation').first()
        nation = nation or Boundary.objects.create(name='United States', level='nation')
        body = GoverningBody.objects.create(
            name='United States Congress', level=GoverningBody.Level.FEDERAL, boundary=nation
        )
    return body


def house():
    return PublicOffice.objects.get_or_create(
        governing_body=congress_body(),
        name='US House of Representatives',
        defaults={
            'chamber_type': PublicOffice.ChamberType.BICAMERAL,
            'bill_prefix': 'H.R.',
            'simple_resolution_prefix': 'H.Res.',
            'concurrent_resolution_prefix': 'H.Con.Res.',
            'joint_resolution_prefix': 'H.J.Res.',
            'total_seats': 435,
        },
    )[0]


def senate():
    return PublicOffice.objects.get_or_create(
        governing_body=congress_body(),
        name='US Senate',
        defaults={
            'chamber_type': PublicOffice.ChamberType.BICAMERAL,
            'bill_prefix': 'S.',
            'simple_resolution_prefix': 'S.Res.',
            'concurrent_resolution_prefix': 'S.Con.Res.',
            'joint_resolution_prefix': 'S.J.Res.',
            'total_seats': 100,
            'seats_per_subdivision': 2,
        },
    )[0]


def congress_start(number):
    return date(2025 + 2 * (number - 119), 1, 3)


def congress_session(number):
    return LegislativeSession.objects.get_or_create(
        governing_body=congress_body(),
        session_id=str(number),
        defaults={
            # 119th, 120th; the 121st is the first that needs more care.
            'name': f'{number}th Congress',
            'start_date': congress_start(number),
            'end_date': congress_start(number + 1),
        },
    )[0]


def current_congress(today=None):
    """A new Congress begins on January 3 of each odd year."""
    return 119 + (((today or date.today()) - timedelta(days=2)).year - 2025) // 2


@dataclass
class Seat:
    """Who represents a district or state in one Congress."""

    subdivision: PoliticalSubdivision
    # In office now, or at the end of a Congress that is over
    holders: list = field(default_factory=list)
    # Left during this Congress
    former: list = field(default_factory=list)
    vacancies: int = 0


def house_loaded(serving):
    """Whether these officials, all from one Congress, include its House."""
    return serving.filter(position__public_office__name='US House of Representatives').count() >= LOADED_HOUSE


def seats(subdivisions, session, today=None):
    """Return a Seat for each subdivision, or None if members aren't loaded."""
    serving = PublicOfficial.objects.filter(
        service_start__lt=session.end_date, service_end__gt=session.start_date
    )
    if not house_loaded(serving):
        return None
    day = min(max(today or date.today(), session.start_date), session.end_date - timedelta(days=1))
    found = {subdivision.pk: Seat(subdivision) for subdivision in subdivisions}
    officials = (
        serving.filter(position__political_subdivision__in=found)
        .select_related('person', 'political_party', 'position')
        .order_by('service_start')
    )
    for official in officials:
        seat = found[official.position.political_subdivision_id]
        if official.service_end <= day:
            seat.former.append(official)
        elif official.service_start <= day:
            seat.holders.append(official)
    for seat in found.values():
        seat.vacancies = max(seat.subdivision.seats - len(seat.holders), 0)
    return list(found.values())


def seats_for_point(point, today=None):
    """Return the House seat and the state's Senate seats for a place.

    Uses the full Census lines of the current Congress. Returns None outside
    every district, or if members aren't loaded.
    """
    session = LegislativeSession.objects.filter(
        governing_body__name='United States Congress', session_id=str(current_congress(today))
    ).first()
    district = session and PoliticalSubdivision.objects.filter(
        session_boundaries__legislative_session=session,
        session_boundaries__boundary__geom__contains=point,
    ).first()
    if not district:
        return None
    state = district.session_boundaries.get(legislative_session=session).boundary.parent
    subdivisions = [*senate_subdivisions(state), district]
    return seats(subdivisions, session, today)


def senate_subdivisions(state):
    """The state as the Senate sees it: one place with two seats. Empty for DC and territories."""
    return PoliticalSubdivision.objects.filter(public_office__name='US Senate', boundary=state)


def tenure(officials):
    """Join back-to-back terms in the same seat. Returns (first, last) pairs, newest first."""
    stretches = []
    for official in sorted(officials, key=lambda official: official.service_start):
        last = stretches[-1][1] if stretches else None
        if (
            last
            and last.position_id == official.position_id
            and last.political_party_id == official.political_party_id
            and official.service_start - last.service_end <= timedelta(days=7)
        ):
            stretches[-1][1] = official
        else:
            stretches.append([official, official])
    return stretches[::-1]
