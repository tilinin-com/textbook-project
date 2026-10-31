FROM registry.p.tilinin.com:8888/docker-hub/debian:trixie-slim

ENV \
	DEBIAN_FRONTEND=noninteractive \
	HELM_BUNDLE_PATH=/helm/bundle

ARG APT_CACHER_NG_SERVICE=

RUN \
	set -xe; \
	test -z "${APT_CACHER_NG_SERVICE}" || \
		echo 'Acquire::http::Proxy "'"${APT_CACHER_NG_SERVICE}"'";' > /etc/apt/apt.conf.d/00proxy.conf ;\
	apt-get update ;\
	apt-get install --no-install-recommends -q -y ca-certificates curl amazon-ecr-credential-helper ;\
	rm -fr /var/log/apt /var/log/*.log /var/lib/apt /var/lib/dpkg /etc/apt/apt.conf.d/00proxy.conf ;\
	mkdir -vp /var/log/apt /var/lib/apt /var/lib/dpkg

RUN \
	set -xe; \
	export HELM_PLUGINS="${HELM_BUNDLE_PATH}/plugins" ;\
	mkdir -vp "${HELM_PLUGINS}" ;\
	cd ${HELM_BUNDLE_PATH} ;\
	set -- curl --fail --retry 5 --retry-delay 5 --connect-timeout 10 -m 120 -fsSL ;\
	"${@}" -o./cosign https://github.com/sigstore/cosign/releases/download/v3.1.2/cosign-linux-amd64 ;\
	"${@}" -o./sops https://github.com/getsops/sops/releases/download/v3.13.3/sops-v3.13.3.linux.amd64 ;\
  "${@}" -o./helm.tgz https://get.helm.sh/helm-v4.2.1-linux-amd64.tar.gz ;\
	tar -avxf helm.tgz --strip-components=1 linux-amd64/helm ;\
	rm -rf helm.tgz ;\
	chmod 0755 cosign sops helm ;\
	./cosign version ;\
	./sops -v --disable-version-check ;\
	./helm version ;\
	./helm plugin install oci://ghcr.io/jkroepke/helm-secrets/secrets:4.7.7 --verify=false ;\
	./helm plugin install oci://ghcr.io/jkroepke/helm-secrets/secrets-getter:4.7.7 --verify=false ;\
	./helm plugin install oci://ghcr.io/jkroepke/helm-secrets/secrets-post-renderer:4.7.7 --verify=false ;\
	unset HELM_PLUGINS ;\
	./helm plugin list

COPY files/helm-wrapper.bash /helm/bundle/helm-wrapper.bash

RUN "${HELM_BUNDLE_PATH}/helm-wrapper.bash" plugin list

CMD [ "bash" ]