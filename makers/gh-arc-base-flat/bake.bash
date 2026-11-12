#!/usr/bin/env bash
set -eo pipefail

src=ghcr.io/actions/actions-runner:${VERSION}
dst=registry.p.tilinin.com:8888/ghcr/actions/actions-runner:${VERSION}-flat

echo Squashing...
echo "FROM ${src}" | buildah build --squash -t "${dst}" -f - .

if ${PUSH:-false}; then
	# buildah push --compression-format=zstd --compression-level=12 "${dst}"
	buildah push "${dst}" "docker-daemon:${dst}"
	buildah rmi "${src}" "${dst}"

	docker push "${dst}"
fi

exit 0

# if docker inspect "${dst}" > /dev/null 2>&1; then
# 	echo "Destination image already exists: ${dst}"
# else
# 	docker inspect "${src}" > /dev/null 2>&1 || docker pull "${src}"
# 	echo Squashing...
# 	echo "FROM docker-daemon:${src}" | buildah build --squash -t "${dst}" -f - .
# 	buildah push --compression-format=zstd --compression-level=12 "${dst}"
# 	# buildah push "${dst}" "docker-daemon:${dst}"
# 	buildah rmi "${src}" "${dst}"
# 	# And then run bake in ../ci-gh-arc-base-default
# 	# docker buildx bake --var "tag=1.2.3-dev" --var "push=false" --set "*.args.RUNNER_IMAGE=${dst}"
# fi
# 
# push="${PUSH:-false}"
# echo "Gh-arc-base-flat is not intended to be pushed, PUSH: ${push}"