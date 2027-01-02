# Configuration

Democrobot reads every secret and per-environment value from environment variables. For local development, copy
`.env.example` in the repository root to `.env` and fill it in; the settings load it automatically. Never commit `.env`.

## Settings modules

Settings live in the `appserver/settings/` package. Choose one with `DJANGO_SETTINGS_MODULE`:

| Module | Used for | Default for |
| --- | --- | --- |
| `appserver.settings.dev` | Local development (`DEBUG` on, localhost only) | `manage.py` |
| `appserver.settings.test` | Running the test suite | |
| `appserver.settings.prod` | Staging and production (HTTPS, secure cookies, HSTS) | `wsgi.py`, `asgi.py` |

## Variables

| Variable | Required | Description |
| --- | --- | --- |
| `DJANGO_SECRET_KEY` | Yes | Long random string used for signing. Generate one per environment. |
| `DATABASE_URL` | Yes | Main database, for example `postgis://user:password@host:5432/democracrm`. |
| `DJANGO_DEBUG` | No | `true` or `false`. Defaults to `true` in dev and `false` elsewhere. |
| `DJANGO_ALLOWED_HOSTS` | In prod | Comma-separated host names the site answers to. |
| `DJANGO_CSRF_TRUSTED_ORIGINS` | In prod | Comma-separated origins, such as `https://democrobot.org`. |
| `DJANGO_STATIC_ROOT` | No | Where `collectstatic` writes files. Defaults to `staticfiles/` in the repository. |
| `DJANGO_SECURE_HSTS_SECONDS` | No | How long browsers must insist on HTTPS, in seconds. Defaults to a year in prod; the Docker server setup starts at `0`. |
| `DJANGO_SESSION_HOURS` | No | Hours before staff have to log in again. Defaults to `12` in prod; two weeks elsewhere. |
| `DJANGO_ADDRESS_LOOKUPS_PER_HOUR` | No | Address lookups allowed per visitor per hour. Defaults to `20`, because each one is charged to the Geocodio account. |
| `PLURAL_API_KEY` | No | Plural (Open States) API key for state legislative data. |
| `GEOCODIO_API_KEY` | No | Geocodio key for address lookup. Without it, address lookup is disabled. |
| `MAPTILER_API_KEY` | No | MapTiler key for map tiles. It is sent to browsers, so restrict it to your domains in MapTiler. |
| `DATALAKE_DATABASE_URL` | No | Legacy staging database read by the older data import commands. |
| `CACHE_URL` | No | Cache server, such as `redis://localhost:6379/0` for Valkey. Defaults to an in-memory cache. |
| `SENTRY_DSN` | No | Enables Sentry error monitoring. |
| `SENTRY_ENVIRONMENT` | No | Environment name reported to Sentry. |
| `SENTRY_TRACES_SAMPLE_RATE` | No | Share of requests traced for performance, from `0.0` to `1.0`. |

Before deploying, run `manage.py check --deploy` with the production settings and fix any warnings.
