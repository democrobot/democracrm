from datetime import date, timedelta

import requests
from django.conf import settings
from django.http import Http404
from django.shortcuts import get_object_or_404, render
from django.views.decorators.http import require_POST
from geocodio.exceptions import GeocodioError

# from accounts.models import OrganizationAccount
from .forms import AddressForm
from .models import Boundary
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
    # A new Congress begins on January 3 of each odd year; the 119th began in 2025.
    current = 119 + ((date.today() - timedelta(days=2)).year - 2025) // 2
    return loaded, min(max(current, loaded[0]), loaded[-1])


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
    return render(request, 'core/state.html', {
        'state': state,
        'views': views,
        'chosen': chosen,
        'chosen_name': dict(views)[chosen],
        'districts': Boundary.objects.filter(
            parent=state, geom_simplified__isnull=False, **district_filter(chosen)
        ).only('namelsad').order_by('geoid'),
        'bounds': _map_bounds(state.geom_simplified),
        'tile_max_zoom': MAX_ZOOM,
    })


@require_POST
def address_lookup(request):
    def problem(message, status):
        return render(request, 'core/address_lookup.html', {'error': message}, status=status)

    form = AddressForm(request.POST)
    if not form.is_valid():
        return problem('Enter an address of up to 100 characters.', 400)
    if not settings.GEOCODIO_API_KEY:
        return problem("Address lookup isn't available right now.", 503)
    # Each lookup is charged to our Geocodio account.
    if over_limit(request, 'address-lookup', settings.ADDRESS_LOOKUPS_PER_HOUR, 60 * 60):
        return problem('Too many lookups. Try again in an hour.', 429)

    address = form.cleaned_data['address']
    try:
        geo_data = geocode_address(address)
    except (GeocodioError, requests.RequestException):
        return problem("That address couldn't be looked up.", 502)
    return render(request, 'core/address_lookup.html', {'address': address, 'geo_data': geo_data})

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
