#!/usr/bin/env bash
set -eo pipefail

docker0_ip=$(ip -j addr show docker0 |jq -r '[.[0].addr_info[]|select(.family == "inet").local]|first')
if nc -z "${docker0_ip}" 3142; then
	APT_CACHER_NG_SERVICE=http://${docker0_ip}:3142
	echo "APT_CACHER_NG_SERVICE: ${APT_CACHER_NG_SERVICE}"
else
	echo "APT_CACHER_NG_SERVICE: none"
fi

set -- --set "*.args.SOURCE_DATE_EPOCH=0"
[[ -z "${APT_CACHER_NG_SERVICE}" ]] || set -- --set "*.args.APT_CACHER_NG_SERVICE=${APT_CACHER_NG_SERVICE}"

if test -n "${AWS_DEFAULT_REGION}" -a -n "${AWS_SECRET_ACCESS_KEY}" -a -n "${AWS_ACCESS_KEY_ID}" -a -n "${AWS_ENDPOINT_URL_S3}"; then
	cache_option="type=s3,bucket=ci-docker-buildx-cache,region=${AWS_DEFAULT_REGION},endpoint_url=${AWS_ENDPOINT_URL_S3},use_path_style=true,name=acheck,prefix=makers/acheck/"
	set -- "${@}" --set "*.cache-from=${cache_option}" --set "*.cache-to=${cache_option},touch_refresh=15m"
fi

set -x
docker buildx bake --var "tag=${VERSION}" --var "push=${PUSH:-false}" "${@}"
