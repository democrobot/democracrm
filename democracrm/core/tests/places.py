from datetime import date
from unittest import mock, skipUnless

from django.conf import settings
from django.contrib.gis.geos import MultiPolygon, Polygon
from django.core.cache import cache
from django.test import TestCase, tag
from django.contrib.gis.gdal import DataSource

from ..models import Boundary, Site, Location


GEOPACKAGE = settings.BASE_DIR / 'data/imports/tlgpkg_2024_a_us_legislative.gpkg'


@tag('external_data')
@skipUnless(GEOPACKAGE.is_file(), f'Needs the Census TIGER GeoPackage at {GEOPACKAGE}')
class DataImportTests(TestCase):

    def test_geodb_load(self):
        ds = DataSource(GEOPACKAGE)
        state_senate_layer = ds[1]

        pa_senate_districts = [f for f in state_senate_layer if str(f['GEOIDFQ']).startswith('610U900US42')]
        self.assertEqual(len(pa_senate_districts), 50)


class BoundaryTests(TestCase):

    def test_boundary_creation(self):
        boundary = Boundary.objects.create(name='Pennsylvania')
        boundary.save()
        self.assertIsInstance(boundary, Boundary)


class SiteTests(TestCase):

    def test_has_docstring(self):
        site = Site.objects.create(name='Example Site')
        self.assertIsNotNone(site.__doc__)

    def test_site_creation(self):
        site = Site.objects.create(name='Example Site')
        site.save()
        self.assertIsInstance(site, Site)

    def test_site_physical_address(self):
        site = Site.objects.create(
            name='PA State Capitol Complex',
            physical_street_number='501',
            physical_street_direction='N',
            physical_street_name='3rd',
            physical_street_suffix='St',
            physical_city='Harrisburg',
            physical_state='PA',
            physical_zip_code='17120'
        )
        site.save()
        address = '501 N 3rd St Harrisburg PA 17120'
        self.assertEqual(site.full_physical_address(), address)

    def test_site_mailing_address(self):
        site = Site.objects.create(
            name='PA Treasury - Unclaimed Property',
            mailing_po_box='P.O. Box 1837',
            mailing_city='Harrisburg',
            mailing_state='PA',
            mailing_zip_code='17105-1837'
        )
        site.save()
        address = 'P.O. Box 1837 Harrisburg PA 17105-1837'
        self.assertEqual(site.full_mailing_address(), address)

    def test_site_coordinates(self):
        # Coordinates for PA Capitol based on Wikipedia
        # https://en.wikipedia.org/wiki/Pennsylvania_State_Capitol
        site = Site.objects.create(
            name='PA State Capitol Complex',
            physical_latitude=40.264444,
            physical_longitude=-76.883611
        )
        site.save()
        coordinates = (40.264444, -76.883611)
        self.assertEqual(site.physical_coordinates(), coordinates)


class LocationTests(TestCase):

    def test_has_docstring(self):
        site = Site.objects.create(name='Example Site')
        self.assertIsNotNone(site.__doc__)

    def test_location_creation(self):
        site = Site.objects.create(name='Example Site')
        site.save()
        location = Location.objects.create(site=site)
        location.save()
        self.assertIsInstance(location, Location)



def square(lon, lat, size=1):
    return MultiPolygon(Polygon.from_bbox((lon, lat, lon + size, lat + size)), srid=4326)


class CongressMapTests(TestCase):

    @classmethod
    def setUpTestData(cls):
        alaska = Boundary.objects.create(name='Alaska', level='state', geom_simplified=square(-170, 60))
        for congress in ('119', '120'):
            Boundary.objects.create(
                name='Alaska Congressional District (at Large)', namelsad='Congressional District (at Large)',
                level='congressional', cdsessn=congress, geoid='0200', parent=alaska,
                geom_simplified=square(-170, 60),
            )

    def setUp(self):
        cache.clear()

    def test_page_lists_districts_for_the_chosen_congress(self):
        response = self.client.get('/us/', {'congress': '120'})
        self.assertContains(response, 'Alaska (1)')
        self.assertContains(response, '/us/tiles/120/')
        self.assertEqual(self.client.get('/us/', {'congress': '5'}).status_code, 404)

    def test_page_opens_on_the_current_congress(self):
        for day, congress in ((date(2027, 1, 2), 119), (date(2027, 1, 3), 120), (date(2026, 6, 1), 119)):
            with mock.patch('core.views.date') as today:
                today.today.return_value = day
                self.assertEqual(self.client.get('/us/').context['congress'], congress)

    def test_page_without_districts(self):
        Boundary.objects.all().delete()
        self.assertContains(self.client.get('/us/'), 'no districts yet')

    def test_tiles_hold_what_is_in_them(self):
        """Includes tiles at the edge of the world, where the margin passes 180 degrees."""
        for tile in ('0/0/0', '2/0/1', '10/29/294'):
            content = self.client.get(f'/us/tiles/120/{tile}.mvt').content
            self.assertIn(b'Alaska Congressional District (at Large)', content, tile)
        self.assertEqual(self.client.get('/us/tiles/120/2/3/1.mvt').content, b'')
        self.assertEqual(self.client.get('/us/tiles/118/0/0/0.mvt').content.count(b'districts'), 0)

    def test_tiles_that_do_not_exist(self):
        for tile in ('11/0/0', '1/2/0', '1/0/2'):
            self.assertEqual(self.client.get(f'/us/tiles/120/{tile}.mvt').status_code, 404)
