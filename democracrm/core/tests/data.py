from django.test import TestCase, tag

from ..utils import (
    create_file,
    scrape_pa_house_committees,
    scrape_pa_house_members,
    scrape_pa_senate_committees,
    scrape_pa_senate_members,
)


class FilePathTests(TestCase):

    def test_cached_file_creation(self):
        file_path = create_file()
        self.assertTrue(file_path.is_file())
        file_path.unlink()


@tag('network')
class DataScrapingTests(TestCase):
    """These fetch live pages from palegis.us."""

    def test_scrape_pa_senate_committees(self):
        scrape_pa_senate_committees()

    def test_scrape_pa_senate_members(self):
        scrape_pa_senate_members()

    def test_scrape_pa_house_committees(self):
        scrape_pa_house_committees()

    def test_scrape_pa_house_members(self):
        scrape_pa_house_members()
