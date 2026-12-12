from django.test import TestCase

from ..models import Boundary
from ..utils import geocode_address

class UtilsTests(TestCase):

    def test_geocoder(self):
        input_address = '10 N 2nd St, Harrisburg, PA 17101'
        output_address = geocode_address(input_address)
        print(output_address)
        self.assertEqual(output_address['results'][0]['formatted_address'], input_address)


def init_boundary():
    boundary = Boundary.objects.create(
        name='Test Boundary',
        level='state'
    )

    return boundary
