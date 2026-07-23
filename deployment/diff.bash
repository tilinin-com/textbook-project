#!/bin/bash
set -euo pipefail

real0="$(realpath -e "${0}")"
workdir="$(dirname "${real0}")"

cd "${workdir}"

#set -x
ename="${1:-dev}"

export HELM_DIFF_USE_UPGRADE_DRY_RUN=true

declare -a changed=()
for component in secrets migrator housekeeper workhorse gate reception swiss prometheus-config; do
	helm diff --detailed-exitcode upgrade "${component}" charts/"${component}" \
		--install -n "${ename}" -f values/"${ename}"/all.yaml -f secrets://values/"${ename}"/"${component}".yaml --debug \
		2> >(grep -v \
			-e 'Error: plugin "diff" exited with error' \
			-e 'Error: identified at least one change, exiting with non-zero exit code (detailed-exitcode parameter enabled)' \
			-e 'level=DEBUG msg="plugin execution failed" pluginName=diff error="exit status 2" exitCode=2 stderr=""' >&2
			) || {
				exit_code=$?
				if [[ "${exit_code}" -eq 2 ]]; then
					changed+=("${component}")
				else
					echo 'Error: plugin "diff" exited with error' >&2
					exit "${exit_code}"
				fi
			}
done

if [[ "${#changed[@]}" -gt 0 ]]; then
	IFS=,; echo "Components changed(${#changed[@]}): ${changed[*]}"
	exit 2
else
	echo "No changes"
fi