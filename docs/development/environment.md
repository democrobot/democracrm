# Development Environment

The quickest way to run DemocraCRM locally is Docker Compose, which starts the app with the same database and cache
versions used everywhere else.

| Component | Version |
| --- | --- |
| Python | 3.14 |
| Django | 5.2 |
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

See [Configuration](../configuration.md) for every setting.
