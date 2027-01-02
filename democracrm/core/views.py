from datetime import date

import requests
from django.conf import settings
from django.contrib.gis.geos import Point
from django.core.paginator import Paginator
from django.http import Http404
from django.shortcuts import get_object_or_404, render
from django.views.decorators.debug import sensitive_post_parameters
from django.views.decorators.http import require_POST
from geocodio.exceptions import GeocodioDataError, GeocodioError

from lobbying.bills import find_bills, get_bill
from lobbying.congress import current_congress, seats, seats_for_point, senate_subdivisions, tenure
from lobbying.models import Legislation, LegislativeCommitteeRole, LegislativeSession, PoliticalSubdivision, PublicOfficial

# from accounts.models import OrganizationAccount
from .forms import AddressForm
from .models import Boundary, Contact
from .rate_limit import over_limit
from .tiles import MAX_ZOOM, district_filter
from .utils import geocode_address

# What each state calls its chambers, where it isn't the Senate or the House of
# Representatives. Nebraska and DC have only one.
UPPER_NAMES = {'NE': 'Legislature', 'DC': 'Council wards', 'PR': 'Senate'}
LOWER_NAMES = {
    'CA': 'State Assembly',
    'MD': 'House of Delegates',
    'NJ': 'General Assembly',
    'NV': 'State Assembly',
    'NY': 'State Assembly',
    'PR': 'House of Representatives',
    'VA': 'House of Delegates',
    'WI': 'State Assembly',
    'WV': 'House of Delegates',
}


def _states():
    return Boundary.objects.filter(level__in=['state', 'territory'])


def _congresses():
    """The Congresses we have a map for, and the one to show first."""
    loaded = sorted(
        int(number)
        for number in Boundary.objects.filter(level='congressional')
        .order_by()
        .values_list('cdsessn', flat=True)
        .distinct()
    )
    if not loaded:
        return [], None
    return loaded, min(max(current_congress(), loaded[0]), loaded[-1])


def _map_bounds(shape):
    """Return the west, south, east and north edges of a shape.

    Alaska crosses 180 degrees, so its far islands are counted as further west
    instead of on the other side of the world.
    """
    boxes = [polygon.extent for polygon in shape]
    if shape.extent[2] - shape.extent[0] > 180:
        boxes = [(w - 360, s, e - 360, n) if w > 0 else (w, s, e, n) for w, s, e, n in boxes]
    west, south, east, north = zip(*boxes)
    return [min(west), min(south), max(east), max(north)]


def index(request):
    """The home page: a map of the US that leads to each state."""
    _, congress = _congresses()
    return render(request, 'core/index.html', {
        'congress': congress,
        'states': _states().exclude(stusps=None).only('name', 'stusps').order_by('name'),
        'tile_max_zoom': MAX_ZOOM,
    })


def state(request, code):
    """One state's congressional and state legislative districts."""
    state = get_object_or_404(_states().defer('geom'), stusps=code.upper())
    congresses, current = _congresses()
    views = [
        (str(number), f'US House, {number}th Congress')
        for number in sorted(congresses, key=lambda number: (number != current, -number))
    ]
    levels = set(
        Boundary.objects.filter(parent=state, geom_simplified__isnull=False)
        .order_by()
        .values_list('level', flat=True)
        .distinct()
    )
    if 'upper_legislative' in levels:
        views.append(('upper', UPPER_NAMES.get(state.stusps, 'State Senate')))
    if 'lower_legislative' in levels:
        views.append(('lower', LOWER_NAMES.get(state.stusps, 'State House of Representatives')))
    if not views:
        raise Http404('No districts for that state yet')
    chosen = request.GET.get('districts', views[0][0])
    if chosen not in dict(views):
        raise Http404('No such districts')
    districts = list(
        Boundary.objects.filter(parent=state, geom_simplified__isnull=False, **district_filter(chosen))
        .only('namelsad')
        .order_by('geoid')
    )
    senators, session = None, None
    if chosen.isdecimal():
        session = LegislativeSession.objects.filter(
            governing_body__name='United States Congress', session_id=chosen
        ).first()
        senators = session and seats(senate_subdivisions(state), session)
        by_boundary = _seats_by_boundary(state, session) if session else {}
        for district in districts:
            district.seat = by_boundary.get(district.pk)
    return render(request, 'core/state.html', {
        'state': state,
        'session': session,
        'senators': senators[0] if senators else None,
        'members_loaded': any(getattr(district, 'seat', None) for district in districts),
        'members': {
            district.pk: ', '.join(
                f'{official} ({official.political_party.initial})' for official in district.seat.holders
            ) or 'Vacant'
            for district in districts if getattr(district, 'seat', None)
        },
        'views': views,
        'chosen': chosen,
        'chosen_name': dict(views)[chosen],
        'districts': districts,
        'bounds': _map_bounds(state.geom_simplified),
        'tile_max_zoom': MAX_ZOOM,
    })


def _seats_by_boundary(state, session):
    """Who holds each House seat in a state, by the boundary it had in that Congress."""
    subdivisions = PoliticalSubdivision.objects.filter(
        session_boundaries__legislative_session=session, session_boundaries__boundary__parent=state
    )
    found = {seat.subdivision.pk: seat for seat in seats(subdivisions, session) or []}
    links = session.subdivisionboundary_set.filter(boundary__parent=state)
    return {
        link.boundary_id: found[link.political_subdivision_id]
        for link in links if link.political_subdivision_id in found
    }


def person(request, pk):
    """Someone who holds or has held public office. Nobody else in the database is shown."""
    officials = list(
        PublicOfficial.objects.filter(person=pk, position__isnull=False, service_start__isnull=False)
        .select_related('person', 'political_party', 'position')
        .order_by('-service_start')
    )
    if not officials:
        raise Http404('No public official with that number')
    sponsored = find_bills(sponsor=pk)
    today = date.today()
    latest = next((official for official in officials if official.service_start <= today), officials[0])
    return render(request, 'core/person.html', {
        'person': latest.person,
        'latest': latest,
        'tenure': tenure(officials),
        'offices': latest.contacts.filter(pk__in=Contact.official()).prefetch_related('site').order_by('pk'),
        'sponsored': sponsored[:10],
        'sponsored_count': sponsored.count(),
        'committees': LegislativeCommitteeRole.objects.filter(
            public_official=latest, service_end=None
        ).select_related('committee', 'committee__parent').order_by('committee__name'),
    })


def bills(request):
    """Find bills by number, words, topic, stage or sponsor."""
    asked = {name: request.GET.get(name, '').strip() for name in ('q', 'topic', 'status', 'sponsor')}
    if not asked['sponsor'].isdecimal():
        asked['sponsor'] = ''
    sponsor = None
    if asked['sponsor']:
        sponsor = PublicOfficial.objects.filter(person=asked['sponsor']).select_related('person').first()
        if not sponsor:
            raise Http404('No public official with that number')
    page = Paginator(find_bills(**asked), 50).get_page(request.GET.get('page'))
    query = request.GET.copy()
    query.pop('page', None)
    topics = Legislation.objects.exclude(policy_area='').order_by('policy_area').values_list('policy_area', flat=True)
    stages = set(Legislation.objects.order_by().values_list('status', flat=True).distinct())
    return render(request, 'core/bills.html', {
        'page': page,
        'asked': asked,
        'sponsor': sponsor,
        'topics': topics.distinct(),
        'stages': [(value, label) for value, label in Legislation.Status.choices if value in stages],
        'query': query.urlencode(),
    })


def bill(request, congress, code, number):
    """One bill: where it stands, who backs it, and everything that has happened to it."""
    found = get_bill(congress, code, number)
    if not found:
        raise Http404('No such bill')
    cosponsors = list(
        found.co_sponsors.select_related('person', 'political_party', 'position')
        .order_by('person__last_name', 'person__first_name')
    )
    return render(request, 'core/bill.html', {
        'bill': found,
        'cosponsors': cosponsors,
        'committees': found.committees.select_related('parent').order_by('name'),
        'actions': found.legislationaction_set.order_by('-order'),
    })


@sensitive_post_parameters('address')
@require_POST
def address_lookup(request):
    """Who represents an address in Congress. The address isn't saved."""
    address = ''

    def problem(message, status):
        return render(request, 'core/address_lookup.html', {'address': address, 'problem': message}, status=status)

    unavailable = 'Address lookup isn’t available right now. You can choose your state on the map instead.'
    form = AddressForm(request.POST)
    if not form.is_valid():
        return problem('Enter an address of up to 100 characters.', 400)
    address = form.cleaned_data['address']
    if not settings.GEOCODIO_API_KEY:
        return problem(unavailable, 503)
    # Each lookup is charged to our Geocodio account.
    if over_limit(request, 'address-lookup', settings.ADDRESS_LOOKUPS_PER_HOUR, 60 * 60):
        return problem('Too many lookups. Try again in an hour.', 429)

    try:
        place = geocode_address(address)['results'][0]
        point = Point(place['location']['lng'], place['location']['lat'], srid=4326)
    except (KeyError, IndexError, GeocodioDataError):
        return problem('We couldn’t find that address. Check the spelling, or add a ZIP code.', 200)
    except (GeocodioError, requests.RequestException):
        return problem(unavailable, 502)
    return render(request, 'core/address_lookup.html', {
        'found_address': place['formatted_address'],
        'seats': seats_for_point(point),
    })

# def organization_root(request, slug):
#     if slug:
#         org_account = OrganizationAccount.objects.get(slug=slug)
#         context = {
#             'org_account': org_account,
#             'description': "Statewide, nonpartisan, volunteer-driven org in PA working to take democracy where it's NEVER been!",
#             'hq_address': 'Philadelphia, PA',
#             'website_url': 'https://www.mohpa.org',
#             'email_address': 'info@mohpa.org',
#             'facebook_handle': 'MarchOnHarrisburg2',
#             'twitter_handle': 'endpacorruption',
#             'instagram_handle': 'mohpa',
#             'tiktok_handle': 'mohpa',
#             'youtube_handle': 'mohpa',
#             'phone_number': '215-345-6789',

#         }
#         return render(request, 'core/organization_root.html', context)
#     else:
#         pass
