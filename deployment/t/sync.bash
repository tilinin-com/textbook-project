#!/bin/bash -xe
real0="$(realpath -e "${0}")"
workdir="$(dirname "${real0}")"
set -eo pipefail

target_values="${workdir}/values"
source_values="${workdir}/../h/values"

cd "${target_values}"
find . -type l -delete

cd "${source_values}"
while read f; do
	d="$(dirname "${f}")"
	target_path="${target_values}/${d}"
	mkdir -p "${target_path}"

	source_file="$(realpath -e "${f}" --relative-to="${target_path}")"
	target_file="${target_values}/${f}"

	[[ -e "${target_file}" ]] || ln -s "${source_file}" "${target_file}"
done < <(find . -type f)
