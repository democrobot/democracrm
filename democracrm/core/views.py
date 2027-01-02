import json
from datetime import date, timedelta

import requests
from django.conf import settings
from django.shortcuts import get_object_or_404, render, redirect
from django.core.serializers import serialize
from django.db.models import Prefetch
from django.http import Http404, JsonResponse
from django.views.decorators.http import require_POST
from geocodio.exceptions import GeocodioError

# from accounts.models import OrganizationAccount
from .models import Boundary
from .forms import AddressForm
from .rate_limit import over_limit
from .tiles import MAX_ZOOM
from .utils import geocode_address

def index(request):
    return render(request, 'core/index.html', {})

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

def us_index(request):
    """The nationwide map of congressional districts, for one Congress."""
    districts = Boundary.objects.filter(level='congressional')
    congresses = sorted(int(c) for c in districts.order_by().values_list('cdsessn', flat=True).distinct())
    if not congresses:
        return render(request, 'core/us_index.html')
    requested = request.GET.get('congress', '')
    # A new Congress begins on January 3 of each odd year; the 119th began in 2025.
    today = date.today()
    current = 119 + ((today - timedelta(days=2)).year - 2025) // 2
    congress = int(requested) if requested.isdecimal() else min(max(current, congresses[0]), congresses[-1])
    if congress not in congresses:
        raise Http404('No map for that Congress')
    states = (
        Boundary.objects.filter(level__in=['state', 'territory'])
        .only('name')
        .order_by('name')
        .prefetch_related(Prefetch(
            'children',
            districts.filter(cdsessn=str(congress)).order_by('geoid').only('name', 'namelsad', 'parent'),
            to_attr='districts',
        ))
    )
    return render(request, 'core/us_index.html', {
        'congress': congress,
        'congresses': congresses,
        'states': states,
        'tile_max_zoom': MAX_ZOOM,
    })

def us_pa_index(request):
    pa_state = get_object_or_404(Boundary, name='Pennsylvania', level='state')
    pa_boundaries = Boundary.objects.filter(parent=pa_state)
    pa_senate = pa_boundaries.filter(geoidfq__startswith='610U900US42')
    pa_house = pa_boundaries.filter(geoidfq__startswith='620L900US42')
    centroid = pa_state.geom.centroid.coords
    return render(request, 'core/us_pa_index.html', {'pa_senate': pa_senate, 'pa_house': pa_house,
                                                     'pa_geojson': pa_state.geom.geojson,
                                                     'centroid': centroid})

def us_pa_geojson(request):
    geojson = serialize('geojson', Boundary.objects.filter(name='Pennsylvania'))
    return JsonResponse(json.loads(geojson), safe=False)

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
