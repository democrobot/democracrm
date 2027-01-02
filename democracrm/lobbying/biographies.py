"""Short official biographies of members of Congress.

They come from the Congressional Directory, which the Government Publishing
Office brings out once or twice a Congress. Its wording is kept as it is.
"""

import re
import unicodedata
from datetime import date, datetime

import requests

EDITION = date(2026, 2, 20)
DIRECTORY_URL = f'https://www.govinfo.gov/content/pkg/CDIR-{EDITION}/text/CDIR-{EDITION}.txt'
DETAILS_URL = f'https://www.govinfo.gov/app/details/CDIR-{EDITION}'

# 'CHRIS VAN HOLLEN, Democrat, of Kensington, MD; born in ...'
HEADER = re.compile(r'(?P<name>[^;]+?), (?:Democrat|Republican|Independent).*?;')
BIRTH_DATE = re.compile(r'\b([A-Z][a-z]+ \d{1,2}, \d{4})')


def fetch_biographies():
    """Download the directory. Returns its biographies, unmatched."""
    response = requests.get(DIRECTORY_URL, timeout=60)
    response.raise_for_status()
    return read_biographies(response.content.decode('utf-8', errors='replace'))


def read_biographies(text):
    """Pick the biographies out of the directory's text. Returns (name, text) pairs."""
    found = []
    for block in re.split(r'\n\s*\n', text):
        # A line that ends in a hyphen carries on with no space: '2018-' '24'
        biography = re.sub(r'\s+', ' ', re.sub(r'-\n\s*', '-', block)).strip()
        header = HEADER.match(biography)
        if header and _is_capitals(header['name']):
            found.append((header['name'], biography))
    return found


def _is_capitals(name):
    """Names are in capitals, apart from the odd small letter as in 'McCLINTOCK'."""
    letters = [letter for letter in name if letter.isalpha()]
    return sum(letter.isupper() for letter in letters) >= 0.7 * len(letters)


def match_biographies(biographies, members):
    """Return biographies by Bioguide ID.

    `members` are congress-legislators records. A biography has to fit exactly
    one member, by last name and birth date. The directory gets some birth dates
    wrong, so the last name and home state will do if no date fits.
    """
    matched = {}
    for name, biography in biographies:
        header, born = biography[:120], _birth_date(biography)
        same_name = [member for member in members if _same_last_name(name, member['name']['last'])]
        fits = [member for member in same_name if member['bio'].get('birthday') == born] or [
            member for member in same_name if re.search(rf'\b{member["terms"][-1]["state"]}\b', header)
        ]
        if len(fits) == 1:
            matched[fits[0]['id']['bioguide']] = biography
    return matched


def _same_last_name(name, last):
    # Some go by one of two last names: the directory has Hernandez for Hernández Rivera.
    return _plain(name).endswith((_plain(last), _plain(last.split(' ')[0]))) and len(last.split(' ')[0]) > 1


def _plain(name):
    name = re.sub(r',? (?:JR|SR|II|III|IV|M\.D)\b.*', '', name, flags=re.IGNORECASE)
    ascii_name = unicodedata.normalize('NFKD', name).encode('ascii', 'ignore').decode()
    return re.sub('[^a-z]', '', ascii_name.lower())


def _birth_date(biography):
    found = BIRTH_DATE.search(biography)
    try:
        return found and datetime.strptime(found[1], '%B %d, %Y').date().isoformat()
    except ValueError:
        return None
