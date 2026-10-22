# DIND_IMAGE is expected to be a dind image like docker.io/docker:29.5.3-dind
ARG DIND_IMAGE=registry.p.tilinin.com:8888/docker-hub/docker:29.5.3-dind
FROM ${DIND_IMAGE}

RUN \
	set -xe; \
	apk update ;\
	apk add docker-credential-ecr-login ;\
	apk cache purge