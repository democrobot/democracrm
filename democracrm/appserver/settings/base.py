"""
Settings shared by every environment.

Values that differ between environments, and every secret, are read from
environment variables (or a .env file at the repository root). See
.env.example for the full list.
"""

from pathlib import Path

import environ
from django.utils.csp import CSP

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
# PostHog product analytics. Off unless a project key is set, because it
# sends every visitor's page views to a third party.
POSTHOG_API_KEY = env('POSTHOG_API_KEY', default='')
POSTHOG_HOST = env('POSTHOG_HOST', default='https://us.i.posthog.com')

# Address lookups allowed per visitor per hour (each one costs money)
ADDRESS_LOOKUPS_PER_HOUR = env.int('DJANGO_ADDRESS_LOOKUPS_PER_HOUR', default=20)

# Application definition

INSTALLED_APPS = [
    # django.contrib.admin, with the site from appserver/admin_site.py
    'appserver.apps.AdminConfig',
    'django.contrib.auth',
    'django.contrib.contenttypes',
    'django.contrib.sessions',
    'django.contrib.messages',
    'django.contrib.staticfiles',
    'django.contrib.gis',
    'django.contrib.postgres',
    'axes',
    'corsheaders',
    'auditlog',
    'django_otp',
    'django_otp.plugins.otp_totp',
    'django_otp.plugins.otp_static',
    'core',
    'data',
    'lobbying',
]

MIDDLEWARE = [
    'django.middleware.security.SecurityMiddleware',
    'django.middleware.csp.ContentSecurityPolicyMiddleware',
    'appserver.middleware.permissions_policy',
    'django.contrib.sessions.middleware.SessionMiddleware',
    'corsheaders.middleware.CorsMiddleware',
    'django.middleware.common.CommonMiddleware',
    'django.middleware.csrf.CsrfViewMiddleware',
    'django.contrib.auth.middleware.AuthenticationMiddleware',
    'django_otp.middleware.OTPMiddleware',
    'auditlog.middleware.AuditlogMiddleware',
    'django.contrib.messages.middleware.MessageMiddleware',
    'django.middleware.clickjacking.XFrameOptionsMiddleware',
    # Last, so it sees the outcome of every login attempt.
    'axes.middleware.AxesMiddleware',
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
                'django.template.context_processors.csp',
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
LOGIN_URL = 'login'
LOGIN_REDIRECT_URL = LOGOUT_REDIRECT_URL = 'index'

# Argon2 for new and changed passwords. The others stay listed so existing
# hashes still verify; each is upgraded to Argon2 at the user's next login.
PASSWORD_HASHERS = [
    'django.contrib.auth.hashers.Argon2PasswordHasher',
    'django.contrib.auth.hashers.PBKDF2PasswordHasher',
    'django.contrib.auth.hashers.PBKDF2SHA1PasswordHasher',
    'django.contrib.auth.hashers.ScryptPasswordHasher',
]

AUTH_PASSWORD_VALIDATORS = [
    {'NAME': 'django.contrib.auth.password_validation.UserAttributeSimilarityValidator'},
    {
        'NAME': 'django.contrib.auth.password_validation.MinimumLengthValidator',
        'OPTIONS': {'min_length': 12},
    },
    {'NAME': 'django.contrib.auth.password_validation.CommonPasswordValidator'},
    {'NAME': 'django.contrib.auth.password_validation.NumericPasswordValidator'},
]

AUTHENTICATION_BACKENDS = [
    # Must come first: refuses logins for locked-out accounts.
    'axes.backends.AxesStandaloneBackend',
    'django.contrib.auth.backends.ModelBackend',
]

# Login rate limiting (django-axes). After 5 failed attempts for the same
# email from the same IP address, that pair is locked out for an hour.
# Locking on the pair means a stranger can't lock someone else out from
# another network. A successful login clears the count.
AXES_FAILURE_LIMIT = env.int('DJANGO_LOGIN_FAILURE_LIMIT', default=5)
AXES_COOLOFF_TIME = env.float('DJANGO_LOGIN_COOLOFF_HOURS', default=1.0)
AXES_LOCKOUT_PARAMETERS = [['username', 'ip_address']]
AXES_RESET_ON_SUCCESS = True
AXES_USERNAME_FORM_FIELD = 'username'
AXES_CLIENT_IP_CALLABLE = 'appserver.client_ip.get_client_ip'
# Number of reverse proxies in front of the app. With 0, the connecting
# address is used; behind one proxy, the last X-Forwarded-For entry is.
TRUSTED_PROXY_COUNT = env.int('DJANGO_TRUSTED_PROXY_COUNT', default=0)

# Public API (core/api.py). Any website may read it, without cookies. Its rate
# limit needs the visitor's real address, so it counts proxies as logins do.
CORS_URLS_REGEX = r'^/api/'
CORS_ALLOW_ALL_ORIGINS = True
NINJA_NUM_PROXIES = TRUSTED_PROXY_COUNT

# Admin. Serving it somewhere other than /admin/ cuts down automated login
# attempts; set DJANGO_ADMIN_URL to a path only staff know, ending in '/'.
ADMIN_URL = env('DJANGO_ADMIN_URL', default='admin/')
# When on, staff must enter a code from an authenticator app (TOTP) or a
# backup code to use the admin. On by default in production.
ADMIN_REQUIRE_2FA = env.bool('DJANGO_ADMIN_REQUIRE_2FA', default=False)
OTP_TOTP_ISSUER = 'Democrobot'

# Audit log (django-auditlog): changes to accounts, groups and two-factor
# devices are recorded with who made them. Admin edits to other records are
# already in Django's admin history.
AUDITLOG_DISABLE_REMOTE_ADDR = False
AUDITLOG_INCLUDE_TRACKING_MODELS = (
    {'model': 'core.useraccount', 'exclude_fields': ['password', 'last_login']},
    'core.organizationaccount',
    'auth.group',
    'otp_totp.totpdevice',
    'otp_static.staticdevice',
)

# Content Security Policy. Pages may load scripts only from this site, from
# pinned CDN files, or from inline <script nonce="{{ csp_nonce }}"> blocks.
# MapLibre needs blob: workers and MapTiler for map styles, tiles and fonts.
_maptiler = 'https://api.maptiler.com'
_cdn = 'https://cdn.jsdelivr.net'
SECURE_CSP = {
    'default-src': [CSP.SELF],
    'script-src': [CSP.SELF, CSP.NONCE, _cdn],
    'style-src': [CSP.SELF, CSP.NONCE, _cdn],
    # unitedstates.github.io has the official photos of members of Congress
    'img-src': [CSP.SELF, 'data:', 'blob:', _maptiler, 'https://unitedstates.github.io'],
    'font-src': [CSP.SELF, _cdn],
    'connect-src': [CSP.SELF, _maptiler],
    'worker-src': [CSP.SELF, 'blob:'],
    'child-src': [CSP.SELF, 'blob:'],
    'frame-ancestors': [CSP.NONE],
    'form-action': [CSP.SELF],
    'base-uri': [CSP.SELF],
    'object-src': [CSP.NONE],
}
if POSTHOG_API_KEY:
    _posthog_assets = POSTHOG_HOST.replace('.i.posthog.com', '-assets.i.posthog.com')
    SECURE_CSP['script-src'].append(_posthog_assets)
    SECURE_CSP['connect-src'] += [POSTHOG_HOST, _posthog_assets]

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
