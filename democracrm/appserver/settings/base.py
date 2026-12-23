"""
Settings shared by every environment.

Values that differ between environments, and every secret, are read from
environment variables (or a .env file at the repository root). See
.env.example for the full list.
"""

from pathlib import Path

import environ

# democracrm/ (the Django project directory, where manage.py lives)
BASE_DIR = Path(__file__).resolve().parent.parent.parent
# Repository root, where .env lives
REPO_DIR = BASE_DIR.parent

env = environ.Env()
environ.Env.read_env(REPO_DIR / '.env')

SECRET_KEY = env('DJANGO_SECRET_KEY')
DEBUG = env.bool('DJANGO_DEBUG', default=False)
ALLOWED_HOSTS = env.list('DJANGO_ALLOWED_HOSTS', default=[])
CSRF_TRUSTED_ORIGINS = env.list('DJANGO_CSRF_TRUSTED_ORIGINS', default=[])

# Third-party API keys. Features that need a key check for it when used,
# so a missing key disables the feature instead of stopping the app.
PLURAL_API_KEY = env('PLURAL_API_KEY', default='')
GEOCODIO_API_KEY = env('GEOCODIO_API_KEY', default='')
# Browser-side map tiles key; restrict it to the site's domains at MapTiler.
MAPTILER_API_KEY = env('MAPTILER_API_KEY', default='')

# Application definition

INSTALLED_APPS = [
    'django.contrib.admin',
    'django.contrib.auth',
    'django.contrib.contenttypes',
    'django.contrib.sessions',
    'django.contrib.messages',
    'django.contrib.staticfiles',
    'django.contrib.gis',
    'django.contrib.postgres',
    'core',
    'data',
    'lobbying',
]

MIDDLEWARE = [
    'django.middleware.security.SecurityMiddleware',
    'django.contrib.sessions.middleware.SessionMiddleware',
    'django.middleware.common.CommonMiddleware',
    'django.middleware.csrf.CsrfViewMiddleware',
    'django.contrib.auth.middleware.AuthenticationMiddleware',
    'django.contrib.messages.middleware.MessageMiddleware',
    'django.middleware.clickjacking.XFrameOptionsMiddleware',
]

ROOT_URLCONF = 'appserver.urls'

TEMPLATES = [
    {
        'BACKEND': 'django.template.backends.django.DjangoTemplates',
        'DIRS': [],
        'APP_DIRS': True,
        'OPTIONS': {
            'context_processors': [
                'django.template.context_processors.debug',
                'django.template.context_processors.request',
                'django.contrib.auth.context_processors.auth',
                'django.contrib.messages.context_processors.messages',
                'core.context_processors.public_keys',
            ],
        },
    },
]

WSGI_APPLICATION = 'appserver.wsgi.application'

# Database
# DATABASE_URL example: postgis://user:password@localhost:5432/democracrm

DATABASES = {
    'default': env.db('DATABASE_URL'),
}

# Optional external staging database used by the legacy data import
# commands. It will be folded into the main database as a 'raw' schema.
if env('DATALAKE_DATABASE_URL', default=''):
    DATABASES['datalake'] = env.db('DATALAKE_DATABASE_URL')

AUTH_USER_MODEL = 'core.UserAccount'

AUTH_PASSWORD_VALIDATORS = [
    {'NAME': 'django.contrib.auth.password_validation.UserAttributeSimilarityValidator'},
    {'NAME': 'django.contrib.auth.password_validation.MinimumLengthValidator'},
    {'NAME': 'django.contrib.auth.password_validation.CommonPasswordValidator'},
    {'NAME': 'django.contrib.auth.password_validation.NumericPasswordValidator'},
]

# Cache. CACHE_URL example: redis://localhost:6379/0 (Valkey speaks the
# Redis protocol). Without it, an in-memory cache is used.

CACHES = {
    'default': env.cache('CACHE_URL', default='locmemcache://'),
}

# Internationalization

LANGUAGE_CODE = 'en-us'
TIME_ZONE = 'America/New_York'
USE_I18N = True
USE_TZ = True

# Static files

STATIC_URL = 'static/'
STATIC_ROOT = env.path('DJANGO_STATIC_ROOT', default=REPO_DIR / 'staticfiles')

DEFAULT_AUTO_FIELD = 'django.db.models.BigAutoField'

# Error monitoring (optional)

SENTRY_DSN = env('SENTRY_DSN', default='')
if SENTRY_DSN:
    import sentry_sdk

    sentry_sdk.init(
        dsn=SENTRY_DSN,
        environment=env('SENTRY_ENVIRONMENT', default='development'),
        traces_sample_rate=env.float('SENTRY_TRACES_SAMPLE_RATE', default=0.0),
        send_default_pii=False,
    )

TEST_RUNNER = 'appserver.test_runner.ProjectTestRunner'
