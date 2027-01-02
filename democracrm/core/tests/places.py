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


class DistrictMapTests(TestCase):

    @classmethod
    def setUpTestData(cls):
        # Alaska's far islands are on the other side of 180 degrees
        shape = square(-170, 60)
        shape.append(square(178, 52)[0])
        cls.alaska = Boundary.objects.create(name='Alaska', level='state', stusps='AK', geom_simplified=shape)
        cls.ohio = Boundary.objects.create(
            name='Ohio', level='state', stusps='OH', geom_simplified=square(-84, 39),
        )
        for congress in ('119', '120'):
            cls.add_district(cls.alaska, 'congressional', '0200', 'At Large', shape, cdsessn=congress)
        cls.add_district(cls.alaska, 'upper_legislative', '0200A', 'State Senate District A', shape)
        cls.add_district(cls.ohio, 'lower_legislative', '39001', 'State House District 1', square(-84, 39))
        cls.add_district(cls.ohio, 'lower_legislative', '39999', 'Abolished District', None)

    @staticmethod
    def add_district(state, level, geoid, name, shape, **kwargs):
        return Boundary.objects.create(
            name=f'{state.name} {name}', namelsad=name, level=level, geoid=geoid,
            stusps=state.stusps, parent=state, geom_simplified=shape, **kwargs,
        )

    def setUp(self):
        cache.clear()

    def test_home_page_leads_to_each_state(self):
        response = self.client.get('/')
        self.assertContains(response, 'href="/us/ak/"')
        self.assertContains(response, 'action="/address-lookup"')
        self.assertRedirects(self.client.get('/us/'), '/')

    def test_home_page_shows_the_current_congress(self):
        for day, congress in ((date(2027, 1, 2), 119), (date(2027, 1, 3), 120), (date(2026, 6, 1), 119)):
            with mock.patch('lobbying.congress.date') as today:
                today.today.return_value = day
                self.assertEqual(self.client.get('/').context['congress'], congress)

    def test_home_page_without_districts(self):
        Boundary.objects.all().delete()
        self.assertContains(self.client.get('/'), 'no districts yet')

    def test_state_page_offers_only_what_the_state_has(self):
        response = self.client.get('/us/ak/')
        self.assertEqual({name for name, _ in response.context['views']}, {'119', '120', 'upper'})
        response = self.client.get('/us/ak/', {'districts': 'upper'})
        self.assertContains(response, 'State Senate: 1 district<')
        self.assertContains(response, '/us/tiles/ak/upper/')
        self.assertEqual(self.client.get('/us/ak/', {'districts': 'lower'}).status_code, 404)
        self.assertEqual(self.client.get('/us/zz/').status_code, 404)

    def test_abolished_districts_are_not_listed(self):
        response = self.client.get('/us/oh/', {'districts': 'lower'})
        self.assertContains(response, 'State House District 1')
        self.assertNotContains(response, 'Abolished')

    def test_map_of_alaska_keeps_its_islands_together(self):
        self.assertEqual(self.client.get('/us/ak/').context['bounds'], [-182, 52, -169, 61])

    def test_tiles_hold_what_is_in_them(self):
        """Includes tiles at the edge of the world, where the margin passes 180 degrees."""
        for tile in ('0/0/0', '2/0/1', '10/29/294'):
            content = self.client.get(f'/us/tiles/us/120/{tile}.mvt').content
            self.assertIn(b'Alaska At Large', content, tile)
        self.assertNotIn(b'Alaska At Large', self.client.get('/us/tiles/us/118/0/0/0.mvt').content)

    def test_state_tiles_leave_out_other_states_districts(self):
        content = self.client.get('/us/tiles/oh/lower/0/0/0.mvt').content
        self.assertIn(b'State House District 1', content)
        self.assertNotIn(b'State House', self.client.get('/us/tiles/ak/lower/0/0/0.mvt').content)
        self.assertIn(b'Alaska', content)  # Neighbours are drawn, without their districts

    def test_tiles_that_do_not_exist(self):
        for tile in ('120/11/0/0', '120/1/2/0', '120/1/0/2', 'counties/0/0/0'):
            self.assertEqual(self.client.get(f'/us/tiles/us/{tile}.mvt').status_code, 404)
