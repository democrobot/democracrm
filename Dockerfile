# Images for Democrobot. `dev` is used by compose.yaml for local work and
# `prod` by compose.prod.yaml for staging and production.
FROM python:3.14-slim AS base

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    UV_PROJECT_ENVIRONMENT=/opt/venv \
    UV_PYTHON_DOWNLOADS=never \
    UV_LINK_MODE=copy \
    PATH=/opt/venv/bin:$PATH

# GeoDjango needs the GDAL, GEOS and PROJ libraries.
RUN apt-get update \
    && apt-get install -y --no-install-recommends gdal-bin \
    && rm -rf /var/lib/apt/lists/*

RUN pip install --no-cache-dir 'uv==0.11.*'

RUN useradd --create-home --uid 1000 app

WORKDIR /app

# Dependencies are installed before the code is copied, so code changes don't
# invalidate that layer.
COPY pyproject.toml uv.lock .python-version ./


FROM base AS dev

RUN uv sync --frozen --no-install-project --group dev

COPY . .
RUN chown -R app:app /app
USER app

WORKDIR /app/democracrm
EXPOSE 8000
CMD ["sh", "-c", "python manage.py migrate --noinput && python manage.py runserver 0.0.0.0:8000"]


FROM base AS prod

ENV DJANGO_SETTINGS_MODULE=appserver.settings.prod

RUN uv sync --frozen --no-install-project --no-dev

# The code stays owned by root, so the running app can't modify it. Make sure
# it can read it, whatever file modes the checkout has.
COPY . .
RUN chmod -R a+rX /app
WORKDIR /app/democracrm

# Settings need these two variables to load; collectstatic uses neither.
RUN DJANGO_SECRET_KEY=build-only DATABASE_URL=postgis://build@localhost/build \
    python manage.py collectstatic --noinput

USER app
EXPOSE 8000
# The number of workers comes from WEB_CONCURRENCY.
CMD ["gunicorn", "appserver.wsgi:application", \
     "--bind", "0.0.0.0:8000", \
     "--worker-tmp-dir", "/dev/shm", \
     "--no-control-socket", \
     "--access-logfile", "-"]
