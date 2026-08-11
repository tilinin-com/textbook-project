FROM debian:stable-slim

ENV DEBIAN_FRONTEND=noninteractive

RUN \
	set -xe; \
	apt-get update ;\
	apt-get install --no-install-recommends -q -y git curl ca-certificates gzip ;\
	rm -fr /var/log/apt /var/log/*.log /var/lib/apt /var/lib/dpkg ;\
	mkdir -vp /var/log/apt /var/lib/apt /var/lib/dpkg

RUN \
	set -xe; \
	curl --fail --retry 5 --retry-delay 5 --connect-timeout 10 -m 120 -fsSLo/usr/local/bin/sops \
    https://github.com/getsops/sops/releases/download/v3.13.3/sops-v3.13.3.linux.amd64 ;\
	chmod 0755 /usr/local/bin/sops ;\
	which sops ;\
	sops -v

RUN \
	set -xe; \
	cd /tmp ;\
	curl --fail --retry 5 --retry-delay 5 --connect-timeout 10 -m 120 -fsSLohelm.tgz \
    https://get.helm.sh/helm-v4.2.1-linux-amd64.tar.gz ;\
	tar -avxf helm.tgz ;\
	install -vpm 0755 -o root -g root linux-amd64/helm /usr/local/bin/helm ;\
	which helm ;\
	helm version ;\
	helm plugin install oci://ghcr.io/jkroepke/helm-secrets/secrets:4.7.7 --verify=false ;\
	helm plugin install oci://ghcr.io/jkroepke/helm-secrets/secrets-getter:4.7.7 --verify=false ;\
	helm plugin install oci://ghcr.io/jkroepke/helm-secrets/secrets-post-renderer:4.7.7 --verify=false ;\
  helm plugin install https://github.com/databus23/helm-diff --verify=false --version 3.15.9 ;\
	helm plugin install https://github.com/dadav/helm-schema --verify=false --version 0.23.4 ;\
	helm plugin list

# Inspired by https://github.com/actions/runner/blob/main/images/Dockerfile : BEGIN
RUN \
	set -xe; \
	useradd --uid 1001 --gid 100 --home-dir /home/runner --shell /bin/bash runner ;\
	usermod -aG sudo runner ;\
	echo "%sudo   ALL=(ALL:ALL) NOPASSWD:ALL" > /etc/sudoers ;\
	echo "Defaults env_keep += \"DEBIAN_FRONTEND\"" >> /etc/sudoers ;\
	install -vpm 0777 -o 1001 -g 100 -d /home/runner

WORKDIR /home/runner
USER runner
# Inspired by https://github.com/actions/runner/blob/main/images/Dockerfile : END

CMD [ "/bin/bash" ]
