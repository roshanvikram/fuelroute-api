FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    DJANGO_SETTINGS_MODULE=fuelroute.settings.prod

WORKDIR /app
COPY requirements.txt .
RUN pip install -r requirements.txt

COPY . .
RUN DJANGO_SECRET_KEY=build-only python manage.py collectstatic --noinput \
    && useradd --create-home app && chown -R app /app
USER app

EXPOSE 8000
# migrate + load the committed fixture (idempotent), then serve. --preload warms the
# station KD-tree and gazetteer once in the master and shares them with the workers.
CMD ["sh", "-c", "python manage.py migrate --noinput && python manage.py loaddata stations && gunicorn fuelroute.wsgi:application --bind 0.0.0.0:${PORT:-8000} --workers ${WEB_CONCURRENCY:-2} --worker-class gthread --threads ${GUNICORN_THREADS:-8} --preload --timeout 30 --access-logfile -"]
