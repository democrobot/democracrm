"""Load states, congressional and state legislative districts from Census TIGER/Line files."""

import shutil
import zipfile
from datetime import date
from pathlib import Path

import requests
from django.contrib.gis.gdal import DataSource
from django.contrib.gis.geos import GEOSGeometry, MultiPolygon
from django.db import connection, transaction
from django.utils import timezone

from core.models import Boundary, ExternalIdentifier
from lobbying.models import (
    GoverningBody,
    LegislativeSession,
    PoliticalSubdivision,
    PublicOffice,
    SubdivisionBoundary,
)

CENSUS_URL = 'https://www2.census.gov/geo/tiger'
STATES_URL = f'{CENSUS_URL}/TIGER2026/STATE/tl_2026_us_state.zip'
# The full files run out to sea. This one follows the shoreline, for drawing.
SHORELINE_URL = f'{CENSUS_URL}/GENZ2025/shp/cb_2025_us_state_500k.zip'
DISTRICT_URLS = {
    119: f'{CENSUS_URL}/TGRGPKG25/tlgpkg_db_2025_a_us_legislative.gpkg.zip',
    120: f'{CENSUS_URL}/TGRGPKG26/tlgpkg_2026_us_legislative.gpkg.zip',
}

TERRITORIES = {'60', '66', '69', '72', '78'}
VOTING_DISTRICTS = 435
DELEGATE_DISTRICTS = 6
# State legislative districts: the level, the layer in the file, and how many
# there are. Update the counts when a newer file changes them.
CHAMBERS = (
    ('upper_legislative', 'Upper', 1958),
    ('lower_legislative', 'Lower', 4873),
)
# Census codes: open water with no district, one at-large member, and a delegate.
UNDEFINED, AT_LARGE, DELEGATE = 'ZZ', '00', '98'
# How much detail to drop from the drawn outlines, in degrees (about 100 m).
TOLERANCE = 0.001


class ImportProblem(Exception):
    """The files don't hold what they should, so nothing was saved."""


def fetch(url, folder):
    """Download a Census zip file and return the map file inside it."""
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    target = folder / url.rsplit('/', 1)[1]
    if not target.exists():
        partial = target.with_name(target.name + '.part')
        with requests.get(url, stream=True, timeout=60) as response:
            response.raise_for_status()
            with partial.open('wb') as file:
                for chunk in response.iter_content(1024 * 1024):
                    file.write(chunk)
        partial.replace(target)
    unpacked = folder / target.stem
    if not unpacked.exists():
        try:
            with zipfile.ZipFile(target) as archive:
                archive.extractall(unpacked)
        except BaseException:
            shutil.rmtree(unpacked, ignore_errors=True)
            target.unlink()
            raise
    return next(file for file in unpacked.rglob('*') if file.suffix in ('.gpkg', '.shp'))


def _features(path, layer_name=''):
    for layer in DataSource(path):
        if layer_name in layer.name:
            return layer
    raise ImportProblem(f'{path.name} has no "{layer_name}" layer')


def _shape(feature):
    # Census uses NAD 83, which is within about a metre of WGS 84.
    geom = GEOSGeometry(feature.geom.wkb, srid=4326)
    return geom if isinstance(geom, MultiPolygon) else MultiPolygon(geom, srid=4326)


def _census_fields(feature):
    return {
        'geoid': feature.get('GEOID'),
        'aland': int(feature.get('ALAND')),
        'awater': int(feature.get('AWATER')),
        'intptlat': feature.get('INTPTLAT'),
        'intptlon': feature.get('INTPTLON'),
        'geom': _shape(feature),
        'source_fetched_at': timezone.now(),
    }


@transaction.atomic
def load_states(states_file, shoreline_file):
    """Load the states, DC and the five territories. Returns how many."""
    outlines = {feature.get('GEOID'): _shape(feature) for feature in _features(shoreline_file)}
    count = 0
    for feature in _features(states_file):
        fields = _census_fields(feature)
        Boundary.objects.update_or_create(
            geoidfq=feature.get('GEOIDFQ'),
            defaults=fields
            | {
                'name': feature.get('NAME'),
                'level': 'territory' if fields['geoid'] in TERRITORIES else 'state',
                'stusps': feature.get('STUSPS'),
                'statens': feature.get('STATENS'),
                'geom_simplified': outlines[fields['geoid']],
                'source_url': STATES_URL,
            },
        )
        count += 1
    if count != 56:
        raise ImportProblem(f'Expected 56 states and territories, but found {count}')
    return count


def _house_and_session(congress):
    """Get or create the House, and the session for this Congress."""
    body = GoverningBody.objects.filter(name='United States Congress').first()
    if not body:
        nation = Boundary.objects.filter(level='nation').first()
        nation = nation or Boundary.objects.create(name='United States', level='nation')
        body = GoverningBody.objects.create(
            name='United States Congress', level=GoverningBody.Level.FEDERAL, boundary=nation
        )
    house, _ = PublicOffice.objects.get_or_create(
        governing_body=body,
        name='US House of Representatives',
        defaults={
            'chamber_type': PublicOffice.ChamberType.BICAMERAL,
            'bill_prefix': 'H.R.',
            'simple_resolution_prefix': 'H.Res.',
            'concurrent_resolution_prefix': 'H.Con.Res.',
            'joint_resolution_prefix': 'H.J.Res.',
            'total_seats': VOTING_DISTRICTS,
        },
    )
    start = 2025 + 2 * (congress - 119)
    session, _ = LegislativeSession.objects.get_or_create(
        governing_body=body,
        session_id=str(congress),
        defaults={
            # 119th, 120th; the 121st is the first that needs more care.
            'name': f'{congress}th Congress',
            'start_date': date(start, 1, 3),
            'end_date': date(start + 2, 1, 3),
        },
    )
    return house, session


@transaction.atomic
def load_districts(congress, path):
    """Load the House districts for one Congress. Returns how many.

    Run it after load_states(). Running it again updates the same records.
    """
    house, session = _house_and_session(congress)
    states = _states()
    voting = delegates = 0
    for feature in _features(path, 'Congressional Districts'):
        fields = _census_fields(feature)
        geoid = fields['geoid']
        state, code = states[geoid[:2]], geoid[2:]
        if code == UNDEFINED:
            continue
        if feature.get('CDSESSN') != str(congress):
            raise ImportProblem(f'{path.name} is not for the {congress}th Congress')
        delegates += code == DELEGATE
        voting += code != DELEGATE
        official_name = feature.get('NAMELSAD')
        name = f'{state.name} {official_name}'
        boundary, _ = Boundary.objects.update_or_create(
            level='congressional',
            cdsessn=str(congress),
            geoid=geoid,
            defaults=fields
            | {
                'name': name,
                'namelsad': official_name,
                'geoidfq': feature.get('GEOIDFQ'),
                'stusps': state.stusps,
                'parent': state,
                'source_url': DISTRICT_URLS[congress],
            },
        )
        # The district lasts from one Congress to the next, so find it by its code.
        district = ExternalIdentifier.objects.find(
            PoliticalSubdivision, ExternalIdentifier.CENSUS_DISTRICT, geoid
        )
        if not district:
            district = PoliticalSubdivision.objects.create(
                public_office=house,
                name=name,
                district=None if code in (AT_LARGE, DELEGATE) else int(code),
            )
            ExternalIdentifier.objects.create(
                content_object=district, scheme=ExternalIdentifier.CENSUS_DISTRICT, value=geoid
            )
        SubdivisionBoundary.objects.update_or_create(
            political_subdivision=district,
            legislative_session=session,
            defaults={'boundary': boundary},
        )
        newest = district.session_boundaries.order_by('-legislative_session__start_date').first()
        district.boundary = newest.boundary
        district.save()
    if (voting, delegates) != (VOTING_DISTRICTS, DELEGATE_DISTRICTS):
        raise ImportProblem(
            f'Expected {VOTING_DISTRICTS} voting and {DELEGATE_DISTRICTS} delegate districts '
            f'for the {congress}th Congress, but found {voting} and {delegates}'
        )
    draw_outlines('congressional', congress)
    return voting + delegates


@transaction.atomic
def load_chamber(level, layer, expected, path):
    """Load the districts of every state's upper or lower chamber.

    Nebraska and DC have a single chamber, which the Census files under upper.
    Only the current lines are kept, because we have no state votes yet.
    """
    states = _states()
    codes = set()
    for feature in _features(path, layer):
        fields = _census_fields(feature)
        geoid = fields['geoid']
        if geoid.endswith('ZZZ'):
            continue
        state = states[geoid[:2]]
        official_name = feature.get('NAMELSAD')
        Boundary.objects.update_or_create(
            level=level,
            geoid=geoid,
            defaults=fields
            | {
                'name': f'{state.name} {official_name}'[:100],
                'namelsad': official_name,
                'geoidfq': feature.get('GEOIDFQ'),
                'stusps': state.stusps,
                'lsy': feature.get('LSY'),
                'parent': state,
                'source_url': DISTRICT_URLS[max(DISTRICT_URLS)],
            },
        )
        codes.add(geoid)
    if len(codes) != expected:
        raise ImportProblem(f'Expected {expected} {layer.lower()} districts, but found {len(codes)}')
    draw_outlines(level)
    # A district that no longer exists may have records linked to it, so it's
    # kept, but without an outline it doesn't appear on the map or in lists.
    Boundary.objects.filter(level=level).exclude(geoid__in=codes).update(geom_simplified=None)
    return len(codes)


def _states():
    return {
        state.geoid: state
        for state in Boundary.objects.filter(level__in=['state', 'territory']).defer('geom')
    }


def draw_outlines(level, congress=None):
    """Make the light outlines: cut at the shoreline, then simplified.

    Each state is simplified as a whole, so neighbours keep a shared edge and
    no gaps open up between districts.
    """
    with connection.cursor() as cursor:
        cursor.execute(
            """
            WITH clipped AS (
                SELECT district.id, district.parent_id,
                       ST_CollectionExtract(
                           ST_Intersection(district.geom, state.geom_simplified), 3) AS geom
                FROM core_boundary district
                JOIN core_boundary state ON state.id = district.parent_id
                WHERE district.level = %s AND (%s::text IS NULL OR district.cdsessn = %s)
            ), simplified AS (
                SELECT id, ST_CoverageSimplify(geom, %s, false)
                           OVER (PARTITION BY parent_id) AS geom
                FROM clipped
            )
            UPDATE core_boundary SET geom_simplified = ST_Multi(simplified.geom)
            FROM simplified WHERE simplified.id = core_boundary.id
            """,
            [level, congress and str(congress), congress and str(congress), TOLERANCE],
        )
