#!/bin/bash
set -euo pipefail

real0="$(realpath -e "${0}")"
workdir="$(dirname "${real0}")"

cd "${workdir}"

#set -x
ename="${1:-dev}"

for component in secrets migrator housekeeper workhorse gate reception swiss prometheusrules; do
  release_values=values/"${ename}"/"${component}".yaml
	[[ "${component}" != "secrets" ]] || release_values="secrets://${release_values}"

	helm upgrade "${component}" charts/"${component}" \
		--install --timeout=5m -n "${ename}" -f values/"${ename}"/all.yaml -f "${release_values}" --debug
done