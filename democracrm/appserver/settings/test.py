"""Settings for running the test suite."""

from .base import *
from .base import env

DEBUG = False
SECRET_KEY = env('DJANGO_SECRET_KEY', default='test-only-not-secret')
ALLOWED_HOSTS = ['testserver', 'localhost']

# Fast hashing keeps the suite quick; never use outside tests.
PASSWORD_HASHERS = ['django.contrib.auth.hashers.MD5PasswordHasher']

# Keep login-failure messages out of the test output.
AXES_VERBOSE = False
