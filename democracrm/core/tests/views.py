from unittest import mock

from django.core.cache import cache
from django.test import TestCase, override_settings
from geocodio.exceptions import GeocodioError


@override_settings(GEOCODIO_API_KEY='test-key', ADDRESS_LOOKUPS_PER_HOUR=2)
class AddressLookupTests(TestCase):

    def setUp(self):
        cache.clear()
        self.addCleanup(cache.clear)
        patcher = mock.patch('core.views.geocode_address', return_value={'results': []})
        self.geocode = patcher.start()
        self.addCleanup(patcher.stop)

    def look_up(self, address='10 N 2nd St, Harrisburg, PA', ip='203.0.113.7'):
        return self.client.post('/address-lookup', {'address': address}, REMOTE_ADDR=ip)

    def test_lookup(self):
        self.assertEqual(self.look_up().status_code, 200)
        self.geocode.assert_called_once_with('10 N 2nd St, Harrisburg, PA')

    def test_only_post_is_allowed(self):
        self.assertEqual(self.client.get('/address-lookup').status_code, 405)

    def test_bad_input_never_reaches_geocodio(self):
        self.assertEqual(self.look_up('').status_code, 400)
        self.assertEqual(self.look_up('x' * 101).status_code, 400)
        self.assertEqual(self.client.post('/address-lookup').status_code, 400)
        self.geocode.assert_not_called()

    def test_each_visitor_is_limited(self):
        self.look_up()
        self.look_up()
        self.assertEqual(self.look_up().status_code, 429)
        self.assertEqual(self.geocode.call_count, 2)
        self.assertEqual(self.look_up(ip='203.0.113.8').status_code, 200)

    @override_settings(GEOCODIO_API_KEY='')
    def test_unavailable_without_a_key(self):
        self.assertEqual(self.look_up().status_code, 503)

    def test_geocodio_errors_are_handled(self):
        self.geocode.side_effect = GeocodioError('secret detail')
        response = self.look_up()
        self.assertEqual(response.status_code, 502)
        self.assertNotContains(response, 'secret detail', status_code=502)


class PageTests(TestCase):

    def test_pennsylvania_page_without_data(self):
        self.assertEqual(self.client.get('/us/pa/').status_code, 404)

    def test_browser_features_are_off(self):
        self.assertIn('camera=()', self.client.get('/').headers['Permissions-Policy'])
