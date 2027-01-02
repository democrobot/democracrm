"""Exit 0 if the app answers a request the way Caddy would send it."""

import os
import urllib.request

host = os.environ['DJANGO_ALLOWED_HOSTS'].split(',')[0]
request = urllib.request.Request(
    'http://127.0.0.1:8000/', headers={'Host': host, 'X-Forwarded-Proto': 'https'}
)
urllib.request.urlopen(request, timeout=4)  # noqa: S310 (fixed address)
