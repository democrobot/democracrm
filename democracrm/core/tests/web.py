from unittest import mock

import requests
from django.test import TestCase

from ..models import Link


class LinkTests(TestCase):

    def setUp(self):
        self.link = Link.objects.create(name='March on Harrisburg Website', url='https://www.mohpa.org')

    def test_link_creation(self):
        self.assertIsInstance(self.link, Link)

    def test_url_responds(self):
        with mock.patch('core.models.web.requests.get') as get:
            get.return_value.status_code = 200
            self.assertTrue(self.link.url_responding())
        get.assert_called_once_with('https://www.mohpa.org', timeout=10)

    def test_url_error_status(self):
        with mock.patch('core.models.web.requests.get') as get:
            get.return_value.status_code = 404
            self.assertFalse(self.link.url_responding())

    def test_url_does_not_respond(self):
        with mock.patch('core.models.web.requests.get', side_effect=requests.ConnectionError):
            self.assertFalse(self.link.url_responding())

    def test_url_times_out(self):
        with mock.patch('core.models.web.requests.get', side_effect=requests.Timeout):
            self.assertFalse(self.link.url_responding())
