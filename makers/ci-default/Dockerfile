FROM debian:stable-slim

ENV DEBIAN_FRONTEND=noninteractive

COPY --chmod=0644 --chown=root:root \
	files/docker.sources /etc/apt/sources.list.d/docker.disabled
COPY --chmod=0644 --chown=root:root \
	files/docker-archive-keyring.gpg /usr/share/keyrings/docker-archive-keyring.gpg

RUN \
	set -xe; \
	apt-get update ;\
	apt-get install --no-install-recommends -q -y \
		apt-transport-https gpg ca-certificates openssh-client \
		git curl jq \
		unzip zip gzip bzip2 xz-utils zstd \
		postgresql-client ;\
	mv /etc/apt/sources.list.d/docker.disabled /etc/apt/sources.list.d/docker.sources ;\
	apt-get update ;\
	apt-get install --no-install-recommends -q -y docker-ce-cli docker-buildx-plugin docker-compose-plugin ;\
	rm -fr /var/log/apt /var/log/*.log /var/lib/apt /var/lib/dpkg ;\
	mkdir -vp /var/log/apt /var/lib/apt /var/lib/dpkg ;\
	groupadd docker --gid 123

RUN \
	set -xe; \
	cd /tmp ;\
	curl --fail --retry 5 --retry-delay 5 --connect-timeout 10 -m 120 -fsSLoaws.zip \
		https://awscli.amazonaws.com/awscli-exe-linux-x86_64.zip ;\
	unzip -q aws.zip ;\
	aws/install --bin-dir /usr/local/bin --install-dir /opt/awscli --update ;\
	aws --version ;\
	rm -fr aws.zip aws

RUN \
	set -xe; \
	curl --fail --retry 5 --retry-delay 5 --connect-timeout 10 -m 120 -fsSLo/usr/local/bin/yq \
		https://github.com/mikefarah/yq/releases/download/v4.53.3/yq_linux_amd64 ;\
	chmod 0755 /usr/local/bin/yq ;\
	yq --version

RUN \
	set -xe; \
	curl --fail --retry 5 --retry-delay 5 --connect-timeout 10 -m 120 -fsSLo/usr/local/bin/kubectl \
		https://dl.k8s.io/v1.36.1/bin/linux/amd64/kubectl ;\
	chmod 0755 /usr/local/bin/kubectl ;\
	kubectl version --client

RUN \
	set -xe; \
	cd /tmp ;\
	curl --fail --retry 5 --retry-delay 5 --connect-timeout 10 -m 120 -fsSLovault.zip \
		https://releases.hashicorp.com/vault/2.0.2/vault_2.0.2_linux_amd64.zip ;\
	unzip -q vault.zip ;\
	install -m 0755 -o root -g root vault /usr/local/bin/vault ;\
	rm -fr vault.zip ;\
	vault --version

RUN \
	set -xe; \
	curl --fail --retry 5 --retry-delay 5 --connect-timeout 10 -m 120 -fsSLo/usr/local/bin/sops \
    https://github.com/getsops/sops/releases/download/v3.13.3/sops-v3.13.3.linux.amd64 ;\
	chmod 0755 /usr/local/bin/sops ;\
	which sops ;\
	sops -v

RUN \
	set -xe; \
	d="$(mktemp -d)" ;\
	cd "${d}" ;\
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
	helm plugin list ;\
	cd / ;\
	rm -rf "${d}"

RUN \
	set -xe ;\
	d="$(mktemp -d)" ;\
	cd "${d}" ;\
	curl --fail --retry 5 --retry-delay 5 --connect-timeout 10 -m 120 -fsSL -o ggcr.tgz \
		https://github.com/google/go-containerregistry/releases/download/v0.21.8/go-containerregistry_Linux_x86_64.tar.gz ;\
	tar -avxf ggcr.tgz ;\
	install -vpm 0755 -o root -g root krane /usr/local/bin/krane ;\
	which krane ;\
	krane version ;\
	install -vpm 0755 -o root -g root crane /usr/local/bin/crane ;\
	which crane ;\
	crane version ;\
	cd / ;\
	rm -rf "${d}"

RUN \
	set -xe ;\
	curl --fail --retry 5 --retry-delay 5 --connect-timeout 10 -m 120 -fsSL -o /usr/local/bin/cosign \
		https://github.com/sigstore/cosign/releases/download/v3.1.2/cosign-linux-amd64 ;\
	chmod 0755 /usr/local/bin/cosign ;\
	which cosign ;\
	cosign version

# Inspired by https://github.com/actions/runner/blob/main/images/Dockerfile : BEGIN
RUN \
	set -xe; \
	useradd --uid 1001 --gid 100 --home-dir /home/runner --shell /bin/bash runner ;\
	usermod -aG sudo runner ;\
	usermod -aG docker runner ;\
	echo "%sudo   ALL=(ALL:ALL) NOPASSWD:ALL" > /etc/sudoers ;\
	echo "Defaults env_keep += \"DEBIAN_FRONTEND\"" >> /etc/sudoers ;\
	install -vpm 0777 -o 1001 -g 100 -d /home/runner

WORKDIR /home/runner
USER runner
# Inspired by https://github.com/actions/runner/blob/main/images/Dockerfile : END

CMD [ "/bin/bash" ]