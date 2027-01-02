"""Map tiles drawn by PostGIS from the light boundary outlines."""

from django.db import connection
from django.http import Http404, HttpResponse
from django.views.decorators.cache import cache_page
from django.views.decorators.http import require_safe

# Closer in, the browser enlarges these tiles instead of asking for new ones.
MAX_ZOOM = 10

# The sets of districts a map can show, by the name used in web addresses.
# A number is a Congress: '120' is the House districts of the 120th.
CHAMBER_LEVELS = {'upper': 'upper_legislative', 'lower': 'lower_legislative'}

LAYER_SQL = """
    SELECT ST_AsMVT(tile, %(layer)s, %(extent)s, 'geom', 'id') FROM (
        SELECT id, stusps, name, ST_AsMVTGeom(
            ST_Transform(geom_simplified, 3857), ST_TileEnvelope(%(z)s, %(x)s, %(y)s),
            %(extent)s, %(extent)s / 64) AS geom
        FROM core_boundary
        WHERE level = ANY(%(levels)s) AND (%(congress)s::text IS NULL OR cdsessn = %(congress)s)
            AND (%(state)s::text IS NULL OR stusps = %(state)s)
            -- Cut at the edge of the world, or a margin past 180 degrees would wrap around
            AND geom_simplified && ST_Transform(ST_Intersection(
                ST_TileEnvelope(%(z)s, %(x)s, %(y)s, margin => 0.02),
                ST_TileEnvelope(0, 0, 0)), 4326)
    ) AS tile
"""


def district_filter(districts):
    """Return the level and Congress for a set of districts, or None."""
    if districts in CHAMBER_LEVELS:
        return {'level': CHAMBER_LEVELS[districts], 'cdsessn': None}
    if districts.isdecimal():
        return {'level': 'congressional', 'cdsessn': districts}
    return None


@require_safe
@cache_page(60 * 60 * 24)
def district_tile(request, area, districts, z, x, y):
    """One tile of districts, with every state on top.

    The area is a state, such as 'pa', or 'us' for all of them.
    """
    wanted = district_filter(districts)
    if not wanted or z > MAX_ZOOM or x >= 2**z or y >= 2**z:
        raise Http404('No such tile')
    # Zoomed out, half-pixel steps are plenty. They drop detail too fine to see,
    # which would otherwise be more than some devices can draw.
    tile = {'z': z, 'x': x, 'y': y, 'extent': 1024 if z < 7 else 4096}
    content = b''
    with connection.cursor() as cursor:
        for layer in (
            {
                'layer': 'districts',
                'levels': [wanted['level']],
                'congress': wanted['cdsessn'],
                'state': None if area == 'us' else area.upper(),
            },
            {'layer': 'states', 'levels': ['state', 'territory'], 'congress': None, 'state': None},
        ):
            cursor.execute(LAYER_SQL, tile | layer)
            content += bytes(cursor.fetchone()[0])
    return HttpResponse(content, content_type='application/vnd.mapbox-vector-tile')
