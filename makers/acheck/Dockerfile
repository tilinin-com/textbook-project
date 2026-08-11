FROM registry.p.tilinin.com:8888/docker-hub/debian:trixie-slim

ENV DEBIAN_FRONTEND=noninteractive

ARG APT_CACHER_NG_SERVICE=

RUN \
	set -xe; \
	test -z "${APT_CACHER_NG_SERVICE}" || \
		echo 'Acquire::http::Proxy "'"${APT_CACHER_NG_SERVICE}"'";' > /etc/apt/apt.conf.d/00proxy.conf ;\
	apt-get update ;\
	apt-get install --no-install-recommends -q -y git curl ca-certificates gzip zstd ;\
	rm -fr /var/log/apt /var/log/*.log /var/lib/apt /var/lib/dpkg /etc/apt/apt.conf.d/00proxy.conf ;\
	mkdir -vp /var/log/apt /var/lib/apt /var/lib/dpkg

WORKDIR /home/runner
ADD . ./files

RUN \
	set -xe; \
	useradd --uid 1001 --gid 100 --home-dir /home/runner --shell /bin/bash runner ;\
	usermod -aG sudo runner ;\
	echo "%sudo   ALL=(ALL:ALL) NOPASSWD:ALL" > /etc/sudoers ;\
	echo "Defaults env_keep += \"DEBIAN_FRONTEND\"" >> /etc/sudoers ;\
	install -vpm 0777 -o 1001 -g 100 -d /home/runner

USER runner

CMD [ "/home/runner/files/acheck.bash" ]
