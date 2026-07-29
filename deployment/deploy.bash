#!/bin/bash
set -euo pipefail

real0="$(realpath -e "${0}")"
workdir="$(dirname "${real0}")"

cd "${workdir}"

[[ "${#}" -gt 0 ]] || set -- \
  prometheus \
  grafana \
	secrets \
	migrator \
	housekeeper \
	workhorse \
	gate \
	reception \
	swiss \
	prometheus-config \
	grafana-config

ns_default=dev
declare -A ns_override=(prometheus monitoring grafana monitoring)

declare -a changed=()

for component in "${@}"; do
	echo "Processing ${component}..."
	ns="${ns_override[${component}]:-${ns_default}}"
  release_values=values/"${ns}"/"${component}".yaml
	[[ "${component}" != "secrets" ]] || release_values="secrets://${release_values}"
	helm diff --detailed-exitcode upgrade "${component}" charts/"${component}" \
		--install -n "${ns}" -f "values/${ns}/all.yaml" -f "${release_values}" \
		2> >(grep -v \
			-e 'Error: plugin "diff" exited with error' \
			-e 'Error: identified at least one change, exiting with non-zero exit code (detailed-exitcode parameter enabled)' \
			-e 'level=DEBUG msg="plugin execution failed" pluginName=diff error="exit status 2" exitCode=2 stderr=""' >&2
			) || {
				exit_code=$?
				if [[ "${exit_code}" -eq 2 ]]; then
					echo "Changes detected, deploying ${component}.."
					changed+=("${component}")
					helm upgrade "${component}" charts/"${component}" \
						--install --timeout=5m -n "${ns}" -f values/${ns}/all.yaml -f "${release_values}" \
						2> >(grep -v \
							-e 'level=INFO msg="found symbolic link in path. Contents of linked file included and used" path=' \
							>&2
							)
				else
					echo 'Error: plugin "diff" exited with error' >&2
					exit "${exit_code}"
				fi
			}
done

if [[ "${#changed[@]}" -gt 0 ]]; then
	IFS=,; echo "Components deployed(${#changed[@]}): ${changed[*]}"
else
	echo "No components deployed"
fi