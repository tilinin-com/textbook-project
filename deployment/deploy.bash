#!/bin/bash
set -eo pipefail

real0="$(realpath -e "${0}")"
workdir="$(dirname "${real0}")"

cd "${workdir}"

function fetch() {
	jq --arg key "${1}" -r '.[$key] // empty' <<< "${2}"
}

declare -a playlist=(
	'{"ns":"monitoring","name":"prometheus","chart":"prometheus"}'
	'{"ns":"monitoring","name":"grafana","chart":"grafana"}'
	'{"ns":"monitoring","name":"prometheus-config","chart":"prometheus-config"}'
	'{"ns":"monitoring","name":"grafana-config","chart":"grafana-config"}'
	'{"ns":"aux","name":"apt-cacher-ng","chart":"apt-cacher-ng"}'
	'{"ns":"aux","name":"devpi","chart":"devpi"}'
	'{"ns":"gha-controller","name":"gha-controller","chart":"gha-controller"}'
	'{"ns":"gha-runners","name":"gha-runners-ci-gh-arc-base-default","chart":"gha-runners"}'
	'{"ns":"gha-runners","name":"aliases","chart":"aliases"}'
	'{"ns":"gha-runners-ci-cosign","name":"secrets","chart":"secrets"}'
	'{"ns":"gha-runners-ci-cosign","name":"gha-runners-ci-cosign","chart":"gha-runners"}'
	'{"ns":"dev","name":"secrets","chart":"secrets"}'
	'{"ns":"dev","name":"migrator","chart":"migrator"}'
	'{"ns":"dev","name":"housekeeper","chart":"housekeeper"}'
	'{"ns":"dev","name":"workhorse","chart":"workhorse"}'
	'{"ns":"dev","name":"gate","chart":"gate"}'
	'{"ns":"dev","name":"reception","chart":"reception"}'
	'{"ns":"dev","name":"swiss","chart":"swiss"}'
	'{"ns":"dev","name":"prometheus-config","chart":"prometheus-config"}'
	'{"ns":"dev","name":"grafana-config","chart":"grafana-config"}'
)

declare -A secret_files=(
	[values/dev/secrets.yaml]=1
	[values/gha-runners/all.yaml]=1
	[values/gha-runners-ci-cosign/secrets.yaml]=1
	[values/gha-runners-ci-cosign/gha-runners-ci-cosign.yaml]=1
)

declare -A components_available ns_available

for item in "${playlist[@]}"; do
	components_available["$(fetch name "${item}")"]=1
	ns_available["$(fetch ns "${item}")"]=1
done

function show_usage() {
	cat <<-EOF
	Usage: ${0} [options] [component1] [component2] ...
	
	Options:
		-n|--namespace <namespace>  Filter by namespace
		-N|--dry-run                Dry run
		-d|--debug                  Helm debug output
		-x|--trace                  Trace
		--diff-context <num>        How many lines of context to show
		-h|--help                   Show this help message
	EOF
}

declare -A components_filter ns_filter
declare -a errors changed
dry_run=
debug=
diff_context=10
while [[ "${#}" -gt 0 ]]; do
	case "${1}" in
		-n|--namespace)
			[[ -n "${ns_available[${2}]}" ]] && ns_filter["${2}"]=1 || errors+=("Unknown namespace: ${2}")
			shift 2;;
		-N|--dry-run) dry_run=1; shift 1;;
		-d|--debug) debug=1; shift 1;;
		-x|--trace) set -x; shift 1;;
		--diff-context) diff_context="${2}"; shift 2;;
		-h|--help) show_usage; exit 0;;
		*) break ;;
	esac
done

[[ "${#}" -eq 0 ]] && set -- "${!components_available[@]}" || {
	for component in "${@}"; do
		[[ -n "${components_available[${component}]}" ]] || errors+=("Unknown component: ${component}")
	done
}

[[ "${#errors[@]}" -gt 0 ]] && {
	for error in "${errors[@]}"; do echo "ERROR: ${error}" >&2; done
	exit 1
}

for item in "${@}"; do
	components_filter["${item}"]=1
done

echo -n "Components filter: "; (IFS=,; echo "${!components_filter[*]}")
[[ "${#ns_filter[@]}" -eq 0 ]] || { echo -n "Namespaces filter: "; (IFS=,; echo "${!ns_filter[*]}"); }

for item in "${playlist[@]}"; do
	component="$(fetch name "${item}")"
	ns="$(fetch ns "${item}")"
	chart="charts/$(fetch chart "${item}")"

	[[ "${#ns_filter[@]}" -eq 0 ]] || [[ -n "${ns_filter["${ns}"]}" ]] || {
		echo "Filtering out by ns mismatch: ${component}@${ns}"
		continue
	}
	[[ -n "${components_filter["${component}"]}" ]] || {
		echo "Filtering out by component name mismatch: ${component}@${ns}"
		continue
	}

	echo "Processing ${component}@${ns}..."

	all_values="values/${ns}/all.yaml"
	[[ -z "${secret_files[${all_values}]}" ]] || all_values="secrets://${all_values}"
  release_values="values/${ns}/${component}.yaml"
	[[ -z "${secret_files[${release_values}]}" ]] || release_values="secrets://${release_values}"

	helm diff --detailed-exitcode ${diff_context:+ --context ${diff_context}} upgrade "${component}" "${chart}" \
		--install -n "${ns}" -f "${all_values}" -f "${release_values}" ${debug:+--debug} \
		2> >(grep -v \
			-e 'Error: plugin "diff" exited with error' \
			-e 'Error: identified at least one change, exiting with non-zero exit code (detailed-exitcode parameter enabled)' \
			-e 'level=DEBUG msg="plugin execution failed" pluginName=diff error="exit status 2" exitCode=2 stderr=""' >&2
			) || {
				exit_code=$?
				if [[ "${exit_code}" -eq 2 ]]; then
					echo "Changes detected, deploying ${component}${dry_run:+ (dry-run)}..."
					changed+=("${component}")
					[[ -n "${dry_run}" ]] || helm upgrade "${component}" "${chart}" \
						--install --timeout=5m -n "${ns}" --create-namespace -f "${all_values}" -f "${release_values}" ${debug:+--debug} \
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
	IFS=,; echo "Components deployed(${#changed[@]}${dry_run:+,dry-run}): ${changed[*]}"
else
	echo "No components deployed"
fi