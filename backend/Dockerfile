FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \\
    PYTHONUNBUFFERED=1 \\
    APP_ENV=production

WORKDIR /app
RUN useradd --system --create-home --home-dir /app foodflow

COPY backend/requirements.txt ./requirements.txt
RUN pip install --no-cache-dir -r requirements.txt
COPY --chown=foodflow:foodflow backend/ ./backend/
COPY --chown=foodflow:foodflow frontend/ ./frontend/
RUN mkdir -p /app/backend/instance && chown -R foodflow:foodflow /app

WORKDIR /app/backend
USER foodflow
EXPOSE 3000
CMD ["sh", "-c", "exec gunicorn --bind 0.0.0.0:${PORT:-3000} --workers 1 --threads 4 --timeout 60 --access-logfile - --error-logfile - app:app"]
