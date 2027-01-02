"""Production and staging settings."""

from .base import *
from .base import MIDDLEWARE, env

DEBUG = False

# HTTPS everywhere. The reverse proxy terminates TLS and sets this header.
SECURE_PROXY_SSL_HEADER = ('HTTP_X_FORWARDED_PROTO', 'https')
SECURE_SSL_REDIRECT = env.bool('DJANGO_SECURE_SSL_REDIRECT', default=True)
SECURE_HSTS_SECONDS = env.int('DJANGO_SECURE_HSTS_SECONDS', default=60 * 60 * 24 * 365)
SECURE_HSTS_INCLUDE_SUBDOMAINS = True
SECURE_HSTS_PRELOAD = False
# Preloading is a one-way commitment for democrobot.org and every subdomain,
# so it's left off on purpose until the deployment is settled. Silencing the
# reminder keeps `check --deploy --fail-level WARNING` usable in CI.
SILENCED_SYSTEM_CHECKS = ['security.W021']
SECURE_CONTENT_TYPE_NOSNIFF = True
SECURE_REFERRER_POLICY = 'strict-origin-when-cross-origin'

# Staff need a second factor for the admin unless this is turned off.
ADMIN_REQUIRE_2FA = env.bool('DJANGO_ADMIN_REQUIRE_2FA', default=True)
# Production sits behind one reverse proxy (see SECURE_PROXY_SSL_HEADER).
TRUSTED_PROXY_COUNT = NINJA_NUM_PROXIES = env.int('DJANGO_TRUSTED_PROXY_COUNT', default=1)

SESSION_COOKIE_SECURE = True
# Only staff log in, so sessions last a working day rather than two weeks.
SESSION_COOKIE_AGE = env.int('DJANGO_SESSION_HOURS', default=12) * 60 * 60
SESSION_COOKIE_HTTPONLY = True
CSRF_COOKIE_SECURE = True
X_FRAME_OPTIONS = 'DENY'

# Static files are served by the app itself (WhiteNoise), compressed and under
# names that include a content hash, so browsers can cache them for good.
# `collectstatic` must run first; the production image does it at build time.
MIDDLEWARE = [
    MIDDLEWARE[0],  # SecurityMiddleware, which has to stay first
    'whitenoise.middleware.WhiteNoiseMiddleware',
    *MIDDLEWARE[1:],
]
STORAGES = {
    'default': {'BACKEND': 'django.core.files.storage.FileSystemStorage'},
    'staticfiles': {'BACKEND': 'whitenoise.storage.CompressedManifestStaticFilesStorage'},
}
