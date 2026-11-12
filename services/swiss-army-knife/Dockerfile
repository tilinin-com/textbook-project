FROM debian:stable-slim

LABEL org.opencontainers.image.title="Swiss Army Knife" \
      org.opencontainers.image.description="Various tools for the development and maintenance." \
      org.opencontainers.image.vendor="Textbook Project" \
      org.opencontainers.image.licenses="BSD-3-Clause" \
      org.opencontainers.image.documentation="https://github.com/tilinin-com/textbook-project/tree/master/docs" \
      org.opencontainers.image.authors="Pavlo Tilinin <pavlo.tilinin@gmail.com>"

ENV DEBIAN_FRONTEND=noninteractive

RUN \
	set -xe; \
	apt-get update ;\
	apt-get install --no-install-recommends -q -y git openssh-client curl ca-certificates jq unzip zip gzip bzip2 xz-utils zstd mariadb-client-core postgresql-client ;\
	rm -fr /var/log/apt /var/log/*.log /var/lib/apt /var/lib/dpkg ;\
	mkdir -vp /var/log/apt /var/lib/apt /var/lib/dpkg

RUN \
	set -xe; \
	cd /tmp ;\
	curl --fail --retry 5 --retry-delay 5 --connect-timeout 10 -m 120 \
		-fsSLoaws.zip \
		https://awscli.amazonaws.com/awscli-exe-linux-x86_64.zip ;\
	unzip -q aws.zip ;\
	aws/install --bin-dir /usr/local/bin --install-dir /opt/awscli --update ;\
	aws --version ;\
	rm -fr aws.zip aws ;\
	mkdir -vp /opt/aws/rds ;\
	curl --fail --retry 5 --retry-delay 5 --connect-timeout 10 -m 120 \
		-fsSLo/opt/aws/rds/global-bundle.pem \
		https://truststore.pki.rds.amazonaws.com/global/global-bundle.pem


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

COPY scripts/* /usr/local/bin/

CMD [ "/bin/bash" ]
