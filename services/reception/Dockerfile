FROM python:3.13-slim-trixie

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1

WORKDIR /app

COPY services/reception/requirements.txt /app/requirements.txt
RUN pip install --no-cache-dir -r /app/requirements.txt

COPY services/_shared/ /app/_shared/
COPY services/reception/app/ /app/app/
COPY services/reception/static/ /app/static/

EXPOSE 8000
CMD ["python", "-m", "app.main"]
