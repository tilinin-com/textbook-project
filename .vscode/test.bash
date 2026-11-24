#!/usr/bin/env bash
set -euo pipefail

# set -x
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
		! [[ -f "${path}/Chart.yaml" ]] || break
		path="$(dirname "${path}")"
	done
	! [[ -f "${path}/Chart.yaml" ]] || echo "${path}"
}

path_below_dir || {
	echo "File is outside of workspace folder (${WORKSPACE_FOLDER}): ${FILE_PATH}"
	exit 2
}

fp="${FILE_PATH}"
fn="$(basename "${fp}")"
workspace_root_dir="${WORKSPACE_FOLDER}"
deployment_dir="${workspace_root_dir}/deployment"

if [[ "${fp}" == "${workspace_root_dir}/ruff.toml" ]]; then
	cd "${workspace_root_dir}"
	venv/bin/ruff check .
elif [[ "${fp}" == "${workspace_root_dir}/deployment/charts/stdapp/values.full.yaml" ]]; then
	cd "$(dirname "${fp}")"
	helm schema -f values.full.yaml -o values.full.schema.json
	cd "${workspace_root_dir}/deployment"
	files/lint.bash
elif is_helm_chart_component "${fp}" "${deployment_dir}/charts"; then
	chart_name="$(basename "$(helm_chart_path)")"
	cd "${deployment_dir}"
	while read clustername; do
		cmd=(helm template "${chart_name}" "charts/${chart_name}" -f ${clustername}/values/dev/all.yaml --dry-run=client --debug -n dev)
		! [[ -f ${clustername}/values/dev/${chart_name}.yaml ]] || cmd+=(-f ${clustername}/values/dev/${chart_name}.yaml)
		"${cmd[@]}"
	done < <(find . \( -name playlist.yaml -o -name playlist.json \) -exec dirname '{}'  \; | uniq )
else
	echo "Don't know what to do with file: ${FILE_PATH}"
	exit 1
fi
