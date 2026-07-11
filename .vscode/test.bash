#!/usr/bin/env bash
set -euo pipefail

#set -x
function path_below_dir() {
	local path="${1:-"${FILE_PATH}"}"
	local base_dir="${2:-"${WORKSPACE_FOLDER}"}"
	[[ "$(realpath -P "--relative-base=${base_dir}" "${path}")" =~ ^/ ]] && return 1 || return 0
}

function is_helm_chart_component() {
	[[ -n "$(helm_chart_path "${@}")" ]]
}

function helm_chart_path() {
	local file_path="${1:-"${FILE_PATH}"}"
	local base_dir="${2:-"${WORKSPACE_FOLDER}"}"

	local path="$(dirname "${file_path}")"
	while path_below_dir "${path}" "${base_dir}"; do
		[[ -f "${path}/Chart.yaml" ]] || {
			path="$(dirname "${path}")"
			continue
		}
		echo "${path}"
		break
	done
}

path_below_dir || {
	echo "File is outside of workspace folder (${WORKSPACE_FOLDER}): ${FILE_PATH}"
	exit 2
}

deployment_dir="${WORKSPACE_FOLDER}/deployment"

if is_helm_chart_component "${FILE_PATH}" "${deployment_dir}"; then
	chart_name="$(basename "$(helm_chart_path)")"
	cd "${deployment_dir}"
	cmd=(helm template "${chart_name}" "charts/${chart_name}" -f values/dev/all.yaml --dry-run=client --debug -n dev)
	! [[ -f values/dev/${chart_name}.yaml ]] || cmd+=(-f values/dev/${chart_name}.yaml)
	"${cmd[@]}"
else
	echo "Don't know what to do with file: ${FILE_PATH}"
	exit 1
fi
