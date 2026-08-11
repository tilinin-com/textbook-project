FROM registry.p.tilinin.com:8888/docker-hub/python:3.13-slim-trixie

RUN \
	set -xe; \
	useradd --uid 1002 --gid 100 --home-dir /home/devpi --shell /bin/bash devpi ;\
	install -vpm 0777 -o 1002 -g 100 -d /home/devpi

WORKDIR /home/devpi

USER devpi

ENV PATH=/home/devpi/.local/bin:/usr/local/bin:/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin

COPY requirements.txt /home/devpi/requirements.txt
RUN set -xe ;\
	pip install --no-cache-dir -r /home/devpi/requirements.txt ;\
	/home/devpi/.local/bin/devpi-init

# Stores the data in /home/devpi/.devpi
CMD ["/home/devpi/.local/bin/devpi-server", "--mirror-cache-expiry", "86400", "--listen", "0.0.0.0:3141"]