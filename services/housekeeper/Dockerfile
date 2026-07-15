# Housekeeper: periodic retention sweep of the data table + /metrics endpoint.
# Build context is the repo root. See docs/mvp/requirements/deployment.md *Dockerfile conventions*.
FROM python:3.13-slim-trixie

WORKDIR /app

COPY services/housekeeper/requirements.txt /app/requirements.txt
RUN pip install --no-cache-dir -r /app/requirements.txt

COPY services/housekeeper /app
COPY services/project_library /app/project_library

CMD ["python", "/app"]
