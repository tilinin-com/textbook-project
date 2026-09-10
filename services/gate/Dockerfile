# Gate: aiohttp service that validates submissions and writes data row + pgmq message.
# Build context is the repo root. See docs/mvp/requirements/deployment.md *Dockerfile conventions*.
FROM python:3.13-slim-trixie

LABEL org.opencontainers.image.title="Gate" \
      org.opencontainers.image.description="Validates and schedules submissions." \
      org.opencontainers.image.vendor="Textbook Project" \
      org.opencontainers.image.licenses="BSD-3-Clause" \
      org.opencontainers.image.documentation="https://github.com/tilinin-com/textbook-project/tree/master/docs" \
      org.opencontainers.image.authors="Pavlo Tilinin <pavlo.tilinin@gmail.com>"

WORKDIR /app

COPY services/gate/requirements.txt /app/requirements.txt
RUN pip install --no-cache-dir -r /app/requirements.txt

COPY services/gate /app
COPY services/project_library /app/project_library

CMD ["python", "/app"]