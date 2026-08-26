#!/usr/bin/env bash
set -eo pipefail

addr=$(ip -j addr show docker0 |jq -r '[.[0].addr_info[]|select(.family == "inet").local]|first')
port=3142
if nc -z "${addr}" "${port}"; then
	APT_CACHER_NG_SERVICE=http://${addr}:${port}
	echo "APT_CACHER_NG_SERVICE: ${APT_CACHER_NG_SERVICE}"
fi

set --
[[ -z "${APT_CACHER_NG_SERVICE}" ]] || set -- --set "*.args.APT_CACHER_NG_SERVICE=${APT_CACHER_NG_SERVICE}"

docker buildx bake --var "tag=${VERSION}" --var "push=${PUSH:-false}" "${@}"