# RUNNER_IMAGE is expected to be a flat image produced by gh-arc-base-flat
ARG RUNNER_IMAGE=registry.p.tilinin.com:8888/ghcr/actions/actions-runner:2.336.0-flat
FROM ${RUNNER_IMAGE}

RUN \
	set -xe; \
	sudo apt-get update ;\
	sudo apt-get install --no-install-recommends -q -y \
		apt-transport-https gpg ca-certificates openssh-client \
		amazon-ecr-credential-helper \
		git curl jq \
		unzip zip gzip bzip2 xz-utils zstd \
		postgresql-client ;\
	sudo rm -fr /var/log/apt /var/log/*.log /var/lib/apt /var/lib/dpkg ;\
	sudo mkdir -vp /var/log/apt /var/lib/apt /var/lib/dpkg

RUN \
	set -xe; \
	d="$(mktemp -d)" ;\
	cd "${d}" ;\
	curl --fail --retry 5 --retry-delay 5 --connect-timeout 10 -m 120 -fsSLoaws.zip \
		https://awscli.amazonaws.com/awscli-exe-linux-x86_64.zip ;\
	unzip -q aws.zip ;\
	sudo aws/install --bin-dir /usr/local/bin --install-dir /opt/awscli --update ;\
	aws --version ;\
	cd / ;\
	rm -rf "${d}"

RUN \
	set -xe; \
	d="$(mktemp -d)" ;\
	cd "${d}" ;\
	curl --fail --retry 5 --retry-delay 5 --connect-timeout 10 -m 120 -fsSL -oyq \
		https://github.com/mikefarah/yq/releases/download/v4.53.3/yq_linux_amd64 ;\
	sudo install -vpm 0755 -o root -g root yq /usr/local/bin/yq ;\
	yq --version ;\
	cd / ;\
	rm -rf "${d}"

RUN \
	set -xe; \
	d="$(mktemp -d)" ;\
	cd "${d}" ;\
	curl --fail --retry 5 --retry-delay 5 --connect-timeout 10 -m 120 -fsSL -okubectl \
		https://dl.k8s.io/v1.36.1/bin/linux/amd64/kubectl ;\
	sudo install -vpm 0755 -o root -g root kubectl /usr/local/bin/kubectl ;\
	which kubectl ;\
	kubectl version --client ;\
	cd / ;\
	rm -rf "${d}"

RUN \
	set -xe; \
	d="$(mktemp -d)" ;\
	cd "${d}" ;\
	curl --fail --retry 5 --retry-delay 5 --connect-timeout 10 -m 120 -fsSL -ovault.zip \
		https://releases.hashicorp.com/vault/2.0.2/vault_2.0.2_linux_amd64.zip ;\
	unzip -q vault.zip ;\
	sudo install -vpm 0755 -o root -g root vault /usr/local/bin/vault ;\
	vault --version ;\
	cd / ;\
	rm -rf "${d}"

RUN \
	set -xe; \
	d="$(mktemp -d)" ;\
	cd "${d}" ;\
	curl --fail --retry 5 --retry-delay 5 --connect-timeout 10 -m 120 -fsSL -osops \
    https://github.com/getsops/sops/releases/download/v3.13.3/sops-v3.13.3.linux.amd64 ;\
	sudo install -vpm 0755 -o root -g root sops /usr/local/bin/sops ;\
	which sops ;\
	sops -v ;\
	cd / ;\
	rm -rf "${d}"

RUN \
	set -xe; \
	d="$(mktemp -d)" ;\
	cd "${d}" ;\
	curl --fail --retry 5 --retry-delay 5 --connect-timeout 10 -m 120 -fsSLohelm.tgz \
    https://get.helm.sh/helm-v4.2.1-linux-amd64.tar.gz ;\
	tar -avxf helm.tgz ;\
	sudo install -vpm 0755 -o root -g root linux-amd64/helm /usr/local/bin/helm ;\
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
	sudo install -vpm 0755 -o root -g root krane /usr/local/bin/krane ;\
	which krane ;\
	krane version ;\
	sudo install -vpm 0755 -o root -g root crane /usr/local/bin/crane ;\
	which crane ;\
	crane version ;\
	cd / ;\
	rm -rf "${d}"

RUN \
	set -xe ;\
	d="$(mktemp -d)" ;\
	cd "${d}" ;\
	curl --fail --retry 5 --retry-delay 5 --connect-timeout 10 -m 120 -fsSL -ocosign \
		https://github.com/sigstore/cosign/releases/download/v3.1.2/cosign-linux-amd64 ;\
	sudo install -vpm 0755 -o root -g root cosign /usr/local/bin/cosign ;\
	which cosign ;\
	cosign version ;\
	cd / ;\
	rm -rf "${d}"