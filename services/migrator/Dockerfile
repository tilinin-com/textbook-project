FROM python:3.13-slim-trixie

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1

WORKDIR /app

COPY services/migrator/requirements.txt /app/requirements.txt
RUN pip install --no-cache-dir -r /app/requirements.txt

COPY services/migrator/alembic.ini /app/alembic.ini
COPY services/migrator/env.py /app/env.py
COPY services/migrator/script.py.mako /app/script.py.mako
COPY services/migrator/versions/ /app/versions/

CMD ["alembic", "-c", "/app/alembic.ini", "upgrade", "head"]
