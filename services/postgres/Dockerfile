FROM postgres:17-trixie

ARG PGMQ_VERSION=v1.11.0

RUN set -eux; \
    apt-get update; \
    apt-get install -y --no-install-recommends \
        build-essential \
        ca-certificates \
        git \
        postgresql-server-dev-17; \
    git clone --depth=1 --branch "${PGMQ_VERSION}" https://github.com/pgmq/pgmq.git /tmp/pgmq; \
    make -C /tmp/pgmq/pgmq-extension; \
    make -C /tmp/pgmq/pgmq-extension install; \
    rm -rf /tmp/pgmq; \
    apt-get purge -y --auto-remove build-essential git postgresql-server-dev-17; \
    rm -rf /var/lib/apt/lists/*

COPY services/postgres/01_pgmq.sql /docker-entrypoint-initdb.d/01_pgmq.sql
