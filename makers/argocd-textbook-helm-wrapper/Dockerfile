FROM registry.p.tilinin.com:8888/docker-hub/debian:trixie-slim

ENV DEBIAN_FRONTEND=noninteractive

ARG APT_CACHER_NG_SERVICE=

RUN \
	set -xe; \
	test -z "${APT_CACHER_NG_SERVICE}" || \
		echo 'Acquire::http::Proxy "'"${APT_CACHER_NG_SERVICE}"'";' > /etc/apt/apt.conf.d/00proxy.conf ;\
	apt-get update ;\
	apt-get install --no-install-recommends -q -y ca-certificates curl ;\
	rm -fr /var/log/apt /var/log/*.log /var/lib/apt /var/lib/dpkg /etc/apt/apt.conf.d/00proxy.conf ;\
	mkdir -vp /var/log/apt /var/lib/apt /var/lib/dpkg

COPY files/helm-wrapper.bash /helm/bundle/helm-wrapper.bash

RUN \
	set -xe; \
	export HELM_BUNDLE_PATH=/helm/bundle ;\
	cd ${HELM_BUNDLE_PATH} ;\
	mkdir -vp plugins ;\
	export HELM_PLUGINS=$(pwd -P)/plugins ;\
	curl --fail --retry 5 --retry-delay 5 --connect-timeout 10 -m 120 -fsSLo./sops \
    https://github.com/getsops/sops/releases/download/v3.13.3/sops-v3.13.3.linux.amd64 ;\
	chmod 0755 ./sops ;\
	./sops -v --disable-version-check ;\
	curl --fail --retry 5 --retry-delay 5 --connect-timeout 10 -m 120 -fsSLohelm.tgz \
    https://get.helm.sh/helm-v4.2.1-linux-amd64.tar.gz ;\
	tar -avxf helm.tgz --strip-components=1 linux-amd64/helm ;\
	rm -rf helm.tgz ;\
	chmod 0755 ./helm ;\
	./helm version ;\
	./helm plugin install oci://ghcr.io/jkroepke/helm-secrets/secrets:4.7.7 --verify=false ;\
	./helm plugin install oci://ghcr.io/jkroepke/helm-secrets/secrets-getter:4.7.7 --verify=false ;\
	./helm plugin install oci://ghcr.io/jkroepke/helm-secrets/secrets-post-renderer:4.7.7 --verify=false ;\
	unset HELM_PLUGINS ;\
	./helm plugin list ;\
	helm="$(pwd -P)/helm-wrapper.bash" ;\
	cd / ;\
	${helm} plugin list

CMD [ "bash" ]