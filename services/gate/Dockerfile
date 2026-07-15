# Gate: aiohttp service that validates submissions and writes data row + pgmq message.
# Build context is the repo root. See docs/mvp/requirements/deployment.md *Dockerfile conventions*.
FROM python:3.13-slim-trixie

WORKDIR /app

COPY services/gate/requirements.txt /app/requirements.txt
RUN pip install --no-cache-dir -r /app/requirements.txt

COPY services/gate /app
COPY services/project_library /app/project_library

CMD ["python", "/app"]
