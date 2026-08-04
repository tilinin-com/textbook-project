#!/usr/bin/env bash
set -eo pipefail

src=ghcr.io/actions/actions-runner:${VERSION}
dst=${src}-flat

if docker inspect "${dst}" > /dev/null 2>&1; then
	echo "Destination image already exists: ${dst}"
else
	docker inspect "${src}" > /dev/null 2>&1 || docker pull "${src}"
	echo Squashing...
	echo "FROM docker-daemon:${src}" | buildah build --squash -t "${dst}" -f - .
	buildah push "${dst}" "docker-daemon:${dst}"
	buildah rmi "${src}" "${dst}"
	# And then run bake in ../ci-gh-arc-base-default
	# docker buildx bake --var "tag=1.2.3-dev" --var "push=false" --set "*.args.RUNNER_IMAGE=${dst}"
fi

push="${PUSH:-false}"
echo "Gh-arc-base-flat is not intended to be pushed, PUSH: ${push}"