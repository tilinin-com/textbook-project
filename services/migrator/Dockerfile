# Migrator: runs `alembic upgrade head` once (with retries) then exits.
# Build context is the repo root. See docs/mvp/requirements/deployment.md *Dockerfile conventions*.
FROM python:3.13-slim-trixie

LABEL org.opencontainers.image.title="Migrator" \
      org.opencontainers.image.description="Maintains the database schema via alembic." \
      org.opencontainers.image.vendor="Textbook Project" \
      org.opencontainers.image.licenses="BSD-3-Clause" \
      org.opencontainers.image.documentation="https://github.com/tilinin-com/textbook-project/tree/master/docs" \
      org.opencontainers.image.authors="Pavlo Tilinin <pavlo.tilinin@gmail.com>"

WORKDIR /app

COPY services/migrator/requirements.txt /app/requirements.txt
RUN pip install --no-cache-dir -r /app/requirements.txt

RUN \
  set -xe ;\
  mkdir -vp /opt/aws/rds ;\
  cd /opt/aws/rds ;\
  python -c "import urllib.request; urllib.request.urlretrieve('https://truststore.pki.rds.amazonaws.com/global/global-bundle.pem', 'global-bundle.pem')" ;\
  python -c "import os; assert os.path.getsize('global-bundle.pem') > 0"

COPY services/migrator /app
COPY services/project_library /app/project_library

CMD ["python", "/app"]
