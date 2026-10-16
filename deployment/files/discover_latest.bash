#!/bin/bash

is_semver() {
	local version="$1"

	# 1. Major, Minor, Patch (Non-negative integers, no leading zeros unless 0)
	local num='(0|[1-9][0-9]*)'

	# 2. Prerelease identifier (Numerics can't have leading zeros; must contain non-digit if zero-prefixed)
	local pre_id='(0|[1-9][0-9]*|[0-9]*[a-zA-Z-][0-9a-zA-Z-]*)'

	# 3. Build metadata identifier (Alphanumerics and hyphens; leading zeros allowed)
	local build_id='[0-9a-zA-Z-]+'

	# Full SemVer 2.0.0 Regex Pattern
	local regex="^${num}\.${num}\.${num}(-${pre_id}(\.${pre_id})*)?(\+${build_id}(\.${build_id})*)?$"

	[[ "$version" =~ $regex ]]
}

set -euo pipefail
real0="$(realpath -s "${0}")"
workdir="$(dirname "${real0}")"

playlist_file="${workdir}/playlist.yaml"

registry="$(yq -r '.cluster.registry' "${playlist_file}")"

echo "Registry: ${registry}"
exit 0

wd="$(pwd)"
tdir="$(mktemp -d)"
cd "${tdir}"
category_delimiter=""
for category in project charts; do
	printf '%s' "${category_delimiter}"
	: ${category_delimiter:=$'\n'}
	echo "${category^^}"

	repo="${registry}/textbook-${category}"
	oras repo ls "${repo}" > items
	while read -r item; do
		oras repo tags "${repo}/${item}" > tags
		rm -f filever_tags
		while read -r tag; do
			semver_tag=$(sed 's/_/+/g' <<< "${tag}") # Antihelm
			is_semver "${semver_tag}" || continue
			version_data="${semver_tag%%+*}"
			build_data="${semver_tag#${version_data}}"
			filever="$(sed 's/-/~/g' <<< "${version_data}")${build_data}"
			echo -e "${filever}\t${tag}" >> filever_tags
		done < tags
		latest_semver=$(sort -V -k1,1 filever_tags | tail -n1 | awk '{print $2}')
		[[ -n "${latest_semver}" ]] || {
			printf "  \e[31m%-20s : N/A\e[0m\n" "${item}"
			continue
		}
		printf "  %-20s : \e[32m%-8s\e[0m : %s/%s:%s\n" "${item}" "${latest_semver}" "${repo}" "${item}" "${latest_semver}"
	done < items
done
cd "${wd}"
rm -fr "${tdir}"
