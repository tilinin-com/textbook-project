#!/bin/bash
set -eo pipefail

real0="$(realpath -e "${0}")"
workdir="$(dirname "${real0}")"

cd "${workdir}"

declare -A ns_override=(
	prometheus monitoring
	grafana monitoring
	gha-controller gha-controller
	gha-runners-ci-gh-arc-base-default gha-runners
	gha-runners-ci-cosign gha-runners
	gha-runners-ci-charts gha-runners
)

declare -A chart_override=(
	gha-runners-ci-gh-arc-base-default gha-runners
	gha-runners-ci-cosign gha-runners
	gha-runners-ci-charts gha-runners
)

declare -A secret_files=(
	values/gha-runners/all.yaml 1
	values/dev/secrets.yaml 1
)

ns_default=dev
dry_run=
debug=
diff_context=
while [[ "${#}" -gt 0 ]]; do
	case "${1}" in
		-n|--namespace) ns_default="${2}"; shift 2;;
		-N|--dry-run) dry_run=1; shift 1;;
		-d|--debug) debug=1; shift 1;;
		-x|--trace) set -x; shift 1;;
		--diff-context) diff_context="${2}"; shift 2;;
		*) break ;;
	esac
done

[[ "${#}" -gt 0 ]] || set -- \
  prometheus \
  grafana \
	gha-controller \
	gha-runners-ci-gh-arc-base-default \
	gha-runners-ci-cosign \
	gha-runners-ci-charts \
	secrets \
	migrator \
	housekeeper \
	workhorse \
	gate \
	reception \
	swiss \
	prometheus-config \
	grafana-config

declare -a changed=()

for component in "${@}"; do
	echo "Processing ${component}..."
	ns="${ns_override[${component}]:-${ns_default}}"
	chart="charts/${chart_override[${component}]:-${component}}"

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