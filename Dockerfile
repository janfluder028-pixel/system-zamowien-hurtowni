FROM python:3.13.9-slim-bookworm

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt && useradd --system --uid 10001 warehouse
COPY . .
RUN DJANGO_SECRET_KEY=static-build DB_PASSWORD=unused python manage.py collectstatic --noinput
USER warehouse
CMD ["gunicorn", "--bind", "0.0.0.0:8000", "config.wsgi:application"]
