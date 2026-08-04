FROM debian:stable-slim

ENV DEBIAN_FRONTEND=noninteractive

RUN \
	set -xe; \
	apt-get update ;\
	apt-get install --no-install-recommends -q -y git curl ca-certificates gzip zstd ;\
	rm -fr /var/log/apt /var/log/*.log /var/lib/apt /var/lib/dpkg ;\
	mkdir -vp /var/log/apt /var/lib/apt /var/lib/dpkg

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

USER runner
CMD [ "/home/runner/run.sh" ]
