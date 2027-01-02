"""Map tiles drawn by PostGIS from the light boundary outlines."""

from django.db import connection
from django.http import Http404, HttpResponse
from django.views.decorators.cache import cache_page
from django.views.decorators.http import require_safe

# Closer in, the browser enlarges these tiles instead of asking for new ones.
MAX_ZOOM = 10

LAYER_SQL = """
    SELECT ST_AsMVT(tile, %(layer)s, %(extent)s, 'geom', 'id') FROM (
        SELECT id, geoid, name, ST_AsMVTGeom(
            ST_Transform(geom_simplified, 3857), ST_TileEnvelope(%(z)s, %(x)s, %(y)s),
            %(extent)s, %(extent)s / 64) AS geom
        FROM core_boundary
        WHERE level = ANY(%(levels)s) AND (%(congress)s::text IS NULL OR cdsessn = %(congress)s)
            -- Cut at the edge of the world, or a margin past 180 degrees would wrap around
            AND geom_simplified && ST_Transform(ST_Intersection(
                ST_TileEnvelope(%(z)s, %(x)s, %(y)s, margin => 0.02),
                ST_TileEnvelope(0, 0, 0)), 4326)
    ) AS tile
"""


@require_safe
@cache_page(60 * 60 * 24)
def congress_tile(request, congress, z, x, y):
    """One tile of congressional districts, with the state lines on top."""
    if z > MAX_ZOOM or x >= 2**z or y >= 2**z:
        raise Http404('No such tile')
    # Zoomed out, half-pixel steps are plenty. They drop detail too fine to see,
    # which would otherwise be more than some devices can draw.
    tile = {'z': z, 'x': x, 'y': y, 'extent': 1024 if z < 7 else 4096}
    content = b''
    with connection.cursor() as cursor:
        for layer in (
            {'layer': 'districts', 'levels': ['congressional'], 'congress': str(congress)},
            {'layer': 'states', 'levels': ['state', 'territory'], 'congress': None},
        ):
            cursor.execute(LAYER_SQL, tile | layer)
            content += bytes(cursor.fetchone()[0])
    return HttpResponse(content, content_type='application/vnd.mapbox-vector-tile')
