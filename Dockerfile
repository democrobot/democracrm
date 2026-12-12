# Development image for DemocraCRM. Production images come with the
# staging deploy (step 9 of the platform architecture plan).
FROM python:3.14-slim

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

WORKDIR /app

# Install dependencies first so code changes don't invalidate this layer.
COPY pyproject.toml uv.lock .python-version ./
RUN uv sync --frozen --no-install-project --group dev

COPY . .

RUN useradd --create-home --uid 1000 app && chown -R app:app /app
USER app

WORKDIR /app/democracrm
EXPOSE 8000
CMD ["sh", "-c", "python manage.py migrate --noinput && python manage.py runserver 0.0.0.0:8000"]
