# Reception: serves the SPA + static assets + JSON API; proxies submissions to gate.
# Build context is the repo root. See docs/mvp/requirements/deployment.md *Dockerfile conventions*.
FROM python:3.13-slim-trixie

WORKDIR /app

COPY services/reception/requirements.txt /app/requirements.txt
RUN pip install --no-cache-dir -r /app/requirements.txt

COPY services/reception /app
COPY services/project_library /app/project_library

CMD ["python", "/app"]
