#!/usr/bin/env bash
set -eo pipefail

docker0_ip=$(ip -j addr show docker0 |jq -r '[.[0].addr_info[]|select(.family == "inet").local]|first')
if nc -z "${docker0_ip}" 3142; then
	APT_CACHER_NG_SERVICE=http://${docker0_ip}:3142
	echo "APT_CACHER_NG_SERVICE: ${APT_CACHER_NG_SERVICE}"
else
	echo "APT_CACHER_NG_SERVICE: none"
fi

set --
[[ -z "${APT_CACHER_NG_SERVICE}" ]] || set -- --set "*.args.APT_CACHER_NG_SERVICE=${APT_CACHER_NG_SERVICE}"

docker buildx bake --var "tag=${VERSION}" --var "push=${PUSH:-false}" "${@}"