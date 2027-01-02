from unittest import mock

from django.core.exceptions import ImproperlyConfigured
from django.test import TestCase, override_settings

from ..models import Boundary
from ..utils import geocode_address


class UtilsTests(TestCase):

    @override_settings(GEOCODIO_API_KEY='test-key')
    def test_geocoder(self):
        input_address = '10 N 2nd St, Harrisburg, PA 17101'
        fake_result = {'results': [{'formatted_address': input_address}]}
        with mock.patch('core.utils.GeocodioClient') as client:
            client.return_value.geocode.return_value = fake_result
            output_address = geocode_address(input_address)
        client.assert_called_once_with('test-key', timeout=10)
        client.return_value.geocode.assert_called_once_with(input_address)
        self.assertEqual(output_address['results'][0]['formatted_address'], input_address)

    @override_settings(GEOCODIO_API_KEY='')
    def test_geocoder_needs_key(self):
        with self.assertRaises(ImproperlyConfigured):
            geocode_address('10 N 2nd St, Harrisburg, PA 17101')


def init_boundary():
    boundary = Boundary.objects.create(
        name='Test Boundary',
        level='state'
    )

    return boundary
