# Workhorse: consumes the pgmq 'new' queue, computes jobs, writes results.
# Build context is the repo root. See docs/mvp/requirements/deployment.md *Dockerfile conventions*.
FROM python:3.13-slim-trixie

WORKDIR /app

COPY services/workhorse/requirements.txt /app/requirements.txt
RUN pip install --no-cache-dir -r /app/requirements.txt

COPY services/workhorse /app
COPY services/project_library /app/project_library

CMD ["python", "/app"]
