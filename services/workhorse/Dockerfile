# Workhorse: consumes the pgmq 'new' queue, computes jobs, writes results.
# Build context is the repo root. See docs/mvp/requirements/deployment.md *Dockerfile conventions*.
FROM python:3.13-slim-trixie

LABEL org.opencontainers.image.title="Workhorse" \
      org.opencontainers.image.description="This is where calculations happen." \
      org.opencontainers.image.vendor="Textbook Project" \
      org.opencontainers.image.licenses="BSD-3-Clause" \
      org.opencontainers.image.documentation="https://github.com/tilinin-com/textbook-project/tree/master/docs" \
      org.opencontainers.image.authors="Pavlo Tilinin <pavlo.tilinin@gmail.com>"

WORKDIR /app

COPY services/workhorse/requirements.txt /app/requirements.txt
RUN pip install --no-cache-dir -r /app/requirements.txt

COPY services/workhorse /app
COPY services/project_library /app/project_library

CMD ["python", "/app"]
