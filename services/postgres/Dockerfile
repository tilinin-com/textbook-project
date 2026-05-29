# PostgreSQL 17 (Debian "trixie") plus the pgmq message-queue extension built from
# source at the pinned tag. See requirements/requirements.md *Service inventory*.
FROM postgres:17-trixie

ARG PGMQ_VERSION=v1.11.0

RUN set -eux; \
    apt-get update; \
    apt-get install -y --no-install-recommends \
        build-essential \
        ca-certificates \
        git \
        postgresql-server-dev-17; \
    git clone --branch "${PGMQ_VERSION}" --depth 1 https://github.com/pgmq/pgmq.git /tmp/pgmq; \
    make -C /tmp/pgmq/pgmq-extension; \
    make -C /tmp/pgmq/pgmq-extension install; \
    rm -rf /tmp/pgmq; \
    apt-get purge -y --auto-remove build-essential git postgresql-server-dev-17; \
    rm -rf /var/lib/apt/lists/*

# Create the pgmq extension in the application database on first boot.
RUN printf 'CREATE EXTENSION pgmq;\n' > /docker-entrypoint-initdb.d/01_pgmq.sql
