import django
import pathlib
import requests

from bs4 import BeautifulSoup
from datetime import datetime
from django.conf import settings

from django.core.exceptions import ImproperlyConfigured
from geocodio import GeocodioClient


def geocode_address(input_address):
    if not settings.GEOCODIO_API_KEY:
        raise ImproperlyConfigured('Set GEOCODIO_API_KEY to use address lookup.')
    geocoder = GeocodioClient(settings.GEOCODIO_API_KEY, timeout=10)
    return geocoder.geocode(input_address)


urls = {
    'pa_senate_committees': {
        'web': 'https://www.palegis.us/senate/committees/committee-list',
        'local': 'data/cached_data/pa_senate_committees.html'
    },
    'pa_senate_members': {
        'web': 'https://www.palegis.us/senate/members',
        'local': 'data/cached_data/pa_senate_members.html'
    },
    'pa_house_committees': {
        'web': 'https://www.palegis.us/house/committees/committee-list',
        'local': 'data/cached_data/pa_house_committees.html'
    },
    'pa_house_members': {
        'web': 'https://www.palegis.us/house/members',
        'local': 'data/cached_data/pa_house_members.html'
    }
}

def ensure_cache_dir():
    """Create the folder the scrapers cache pages in, if it's missing."""
    cache_dir = settings.BASE_DIR / 'data/cached_data'
    cache_dir.mkdir(parents=True, exist_ok=True)
    return cache_dir


def create_file():
    ensure_cache_dir()
    test = open(settings.BASE_DIR / 'data/cached_data/test.html', 'w')
    file_path = pathlib.Path(test.name)
    test.write('<html></html>')
    test.close()
    return file_path


def read_pa_senate_committees():
    pass


def scrape_pa_senate_committees():
    ensure_cache_dir()

    # Scrape committee data
    # Caching to address rate limiting

    pa_senate_committees_file = pathlib.Path(settings.BASE_DIR / urls['pa_senate_committees']['local'])

    if pa_senate_committees_file.is_file() and \
        datetime.fromtimestamp(pa_senate_committees_file.stat().st_mtime).date() == datetime.now().date():
        print('Using PA Senate Committee cached data')
        page = open(pa_senate_committees_file, 'r').read()
    else:
        print('Using PA Senate Committee web data')
        response = requests.get(urls['pa_senate_committees']['web'], timeout=30)
        print(response.status_code)
        page = response.text
        cached_page = open(pa_senate_committees_file, 'w')
        cached_page.write(page)
        cached_page.close()
    
    soup = BeautifulSoup(page, 'html.parser')
    committee_list = soup.find('div', class_='committee-list')
    pa_senate_committees_csv = open(settings.BASE_DIR / 'data/cached_data/pa_senate_committees.csv', 'w')
    pa_senate_committees_csv.write(committee_list.text)
    pa_senate_committees_csv.close()
    
    print(f'PA Senate Committees: found {len(committee_list) or 0} results')

def scrape_pa_senate_members():
    ensure_cache_dir()

    # Scrape member data
    # - Get leadership assignments
    # - Get committee assignments

    pa_senate_members_file = pathlib.Path(settings.BASE_DIR / urls['pa_senate_members']['local'])

    if pa_senate_members_file.is_file() and \
        datetime.fromtimestamp(pa_senate_members_file.stat().st_mtime).date() == datetime.now().date():
        print('Using PA Senate Members cached data')
        page = open(pa_senate_members_file, 'r').read()
    else:
        print('Using PA Senate Members web data')
        page = requests.get(urls['pa_senate_members']['web'], timeout=30).text
        cached_page = open(pa_senate_members_file, 'w')
        cached_page.write(page)
        cached_page.close()
        
    soup = BeautifulSoup(page, 'html.parser')
    member_list = soup.find_all('div', class_='member')
        
    print(f'PA Senate Members: found {len(member_list)} results')

def scrape_pa_house_committees():
    ensure_cache_dir()
    # Scrape committee data
    # Caching to address rate limiting

    pa_house_committees_file = pathlib.Path(settings.BASE_DIR / urls['pa_house_committees']['local'])

    if pa_house_committees_file.is_file() and \
        datetime.fromtimestamp(pa_house_committees_file.stat().st_mtime).date() == datetime.now().date():
        print('Using PA House Committee cached data')
        page = open(pa_house_committees_file, 'r').read()
    else:
        print('Using PA House Committee web data')
        response = requests.get(urls['pa_house_committees']['web'], timeout=30)
        print(response.status_code)
        page = response.text
        cached_page = open(pa_house_committees_file, 'w')
        cached_page.write(page)
        cached_page.close()
    
    soup = BeautifulSoup(page, 'html.parser')
    committee_list = soup.find('div', class_='committee-list')
    pa_house_committees_csv = open(settings.BASE_DIR / 'data/cached_data/pa_house_committees.csv', 'w')
    pa_house_committees_csv.write(committee_list.text)
    pa_house_committees_csv.close()
    
    print(f'PA House Committees: found {len(committee_list) or 0} results')

def scrape_pa_house_members():
    ensure_cache_dir()
    # Scrape member data
    # - Get leadership assignments
    # - Get committee assignments

    pa_house_members_file = pathlib.Path(settings.BASE_DIR / urls['pa_house_members']['local'])

    if pa_house_members_file.is_file() and \
        datetime.fromtimestamp(pa_house_members_file.stat().st_mtime).date() == datetime.now().date():
        print('Using PA House Members cached data')
        page = open(pa_house_members_file, 'r').read()
    else:
        print('Using PA House Members web data')
        response = requests.get(urls['pa_house_members']['web'], timeout=30)
        print(response.status_code)
        page = response.text
        cached_page = open(pa_house_members_file, 'w')
        cached_page.write(page)
        cached_page.close()
        
    soup = BeautifulSoup(page, 'html.parser')
    member_list = soup.find_all('div', class_='member')
        
    print(f'PA House Members: found {len(member_list)} results')
