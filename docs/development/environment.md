# Development Environment

The quickest way to run DemocraCRM locally is Docker Compose, which starts the app with the same database and cache
versions used everywhere else.

| Component | Version |
| --- | --- |
| Python | 3.14 |
| Django | 6.1 |
| PostgreSQL | 18, with PostGIS 3.6 |
| Valkey (cache) | 9 |

## With Docker (recommended)

Install Docker, then from the repository root:

    docker compose up --build

The app runs at <http://localhost:8000> and reloads when you edit code. Migrations run on startup. To run other
management commands:

    docker compose exec web python manage.py createsuperuser
    docker compose exec web python manage.py test --settings=appserver.settings.test

`docker compose down` stops everything; add `--volumes` to also delete the database.

## Without Docker

You'll need Python 3.14, [uv](https://docs.astral.sh/uv/), the GDAL library, and a PostgreSQL server with PostGIS
(you can start just the database and cache with `docker compose up db valkey`).

    uv sync
    cp .env.example .env    # then edit DATABASE_URL and DJANGO_SECRET_KEY
    cd democracrm
    uv run python manage.py migrate
    uv run python manage.py runserver

On a Mac, Homebrew provides the rest: `brew install postgresql@18 postgis`. Django doesn't look in Homebrew's folder for
GDAL, so set `DYLD_FALLBACK_LIBRARY_PATH=/opt/homebrew/lib` and run `.venv/bin/python` directly instead of `uv run`.

See [Configuration](../configuration.md) for every setting.

## Tests and checks

`manage.py test` runs the `core`, `data` and `lobbying` tests. Tests that reach the internet or need large downloaded files are tagged and left out unless you ask for them:

    python manage.py test --tag network        # live scrapers
    python manage.py test --tag external_data  # needs files in data/imports/

The **CI** workflow runs on every pull request and on `main`:

| Job | What it checks |
| --- | --- |
| Tests | system checks, no missing migrations, the test suite on PostGIS 18, and `check --deploy` against the production settings |
| Lint | `ruff check .` for syntax errors, undefined names and similar mistakes |
| Dependency audit | every locked package against known vulnerabilities (`pip-audit`) |
| Secret scan | the whole git history with `gitleaks`; dealt-with old findings are listed in `.gitleaksignore` |

Dependabot opens weekly pull requests for Python packages, GitHub Actions and Docker images. CodeQL code scanning runs once the repository is public.
