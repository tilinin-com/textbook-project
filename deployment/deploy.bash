#!/bin/bash
set -eo pipefail

real0="$(realpath -e "${0}")"
workdir="$(dirname "${real0}")"

cd "${workdir}"

function fetch() {
	jq --arg key "${1}" -r 'if (.[$key]|type == "array") then .[$key][] else .[$key] // empty end' <<< "${2}"
}

function has_key() {
	jq -e --arg key "${1}" -r '.[$key]|type != "null"' > /dev/null 2>&1 <<< "${2}" || return 1
}

declare -a playlist=(
	'{"ns":"external-secrets","name":"external-secrets"}'

	'{"ns":"kube-system","name":"rbac"}'

	'{"ns":"envoy","name":"envoy-gateway-crds"}'
	'{"ns":"envoy","name":"serviceaccounts"}'
	'{"ns":"envoy","name":"secretstores"}'
	'{"ns":"envoy","name":"secrets"}'
	'{"ns":"envoy","name":"envoy-gateway-controller"}'

	'{"ns":"monitoring","name":"serviceaccounts"}'
	'{"ns":"monitoring","name":"secretstores"}'
	'{"ns":"monitoring","name":"secrets"}'
	'{"ns":"monitoring","name":"prometheus"}'
	'{"ns":"monitoring","name":"prometheus-config"}'
	'{"ns":"monitoring","name":"grafana"}'
	'{"ns":"monitoring","name":"grafana-config"}'

	'{"ns":"aux","name":"serviceaccounts"}'
	'{"ns":"aux","name":"secretstores"}'
	'{"ns":"aux","name":"secrets"}'
	'{"ns":"aux","name":"apt-cacher-ng","f":["all.yaml","apt-cacher-ng.yaml"]}'
	'{"ns":"aux","name":"devpi","f":["all.yaml","devpi.yaml"]}'
	'{"ns":"aux","name":"dgt","f":["all.yaml","dgt.yaml"]}'

	'{"ns":"gha-controller","name":"gha-controller"}'

	'{"ns":"gha-runners","name":"serviceaccounts"}'
	'{"ns":"gha-runners","name":"secretstores"}'
	'{"ns":"gha-runners","name":"secrets"}'
	'{"ns":"gha-runners","name":"gha-runners-ci-gh-arc-base-default","chart":"gha-runners",
		"f":["all.yaml","gha-runners-ci-gh-arc-base-default.yaml"]}'
	'{"ns":"gha-runners","name":"aliases"}'

	'{"ns":"gha-runners-ci-cosign","name":"serviceaccounts"}'
	'{"ns":"gha-runners-ci-cosign","name":"secretstores"}'
	'{"ns":"gha-runners-ci-cosign","name":"secrets"}'
	'{"ns":"gha-runners-ci-cosign","name":"gha-runners-ci-cosign","chart":"gha-runners",
		"f":["all.yaml","gha-runners-ci-cosign.yaml"]}'

	'{"ns":"argocd","name":"serviceaccounts"}'
	'{"ns":"argocd","name":"secretstores"}'
	'{"ns":"argocd","name":"secrets"}'
	'{"ns":"argocd","name":"argocd"}'
	'{"ns":"argocd","name":"argocd-config"}'
	
	'{"ns":"kyverno","name":"serviceaccounts"}'
	'{"ns":"kyverno","name":"secretstores"}'
	'{"ns":"kyverno","name":"secrets"}'
	'{"ns":"kyverno","name":"kyverno"}'
	
	'{"ns":"dev","name":"serviceaccounts"}'
	'{"ns":"dev","name":"secretstores"}'
	'{"ns":"dev","name":"secrets"}'
	'{"ns":"dev","name":"rbac"}'
	'{"ns":"dev","name":"migrator","f":["all.yaml","migrator.yaml"]}'
	'{"ns":"dev","name":"housekeeper","f":["all.yaml","housekeeper.yaml"]}'
	'{"ns":"dev","name":"workhorse","f":["all.yaml","workhorse.yaml"]}'
	'{"ns":"dev","name":"gate","f":["all.yaml","gate.yaml"]}'
	'{"ns":"dev","name":"reception","f":["all.yaml","reception.yaml"]}'
	'{"ns":"dev","name":"swiss","f":["all.yaml","swiss.yaml"]}'
	'{"ns":"dev","name":"prometheus-config"}'
	'{"ns":"dev","name":"grafana-config"}'

	'{"ns":"qa","name":"serviceaccounts"}'
	'{"ns":"qa","name":"secretstores"}'
	'{"ns":"qa","name":"secrets"}'
	'{"ns":"qa","name":"rbac"}'
	'{"ns":"qa","name":"kyverno-config"}'
	'{"ns":"qa","name":"textbook-appset"}'

	'{"ns":"prod","name":"serviceaccounts"}'
	'{"ns":"prod","name":"secretstores"}'
	'{"ns":"prod","name":"secrets"}'
	'{"ns":"prod","name":"rbac"}'
	'{"ns":"prod","name":"kyverno-config"}'
	'{"ns":"prod","name":"textbook-appset"}'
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

# echo -n "Components filter: "; (IFS=,; echo "${!components_filter[*]}")
# [[ "${#ns_filter[@]}" -eq 0 ]] || { echo -n "Namespaces filter: "; (IFS=,; echo "${!ns_filter[*]}"); }

for item in "${playlist[@]}"; do
	component="$(fetch name "${item}")"
	ns="$(fetch ns "${item}")"

	if has_key chart "${item}"; then
		chart="charts/$(fetch chart "${item}")"
	else
		chart="charts/${component}"
	fi

	[[ "${#ns_filter[@]}" -eq 0 ]] || [[ -n "${ns_filter["${ns}"]}" ]] || {
		# echo "Filtering out by ns mismatch: ${component}@${ns}"
		continue
	}
	[[ -n "${components_filter["${component}"]}" ]] || {
		# echo "Filtering out by component name mismatch: ${component}@${ns}"
		continue
	}

	echo "Processing ${component}@${ns}..."

	declare -a arg_value_files=()
	if has_key "f" "${item}"; then
		while read -r value_file; do
			value_file_path="${value_file#secrets://}"
			value_file_secret_prefix="${value_file%${value_file_path}}"
			arg_value_files+=(-f "${value_file_secret_prefix}values/${ns}/${value_file_path}")
		done < <(fetch f "${item}")
	else
		arg_value_files+=(-f "values/${ns}/${component}.yaml")
	fi

	helm diff --detailed-exitcode ${diff_context:+ --context ${diff_context}} upgrade "${component}" "${chart}" \
		--install -n "${ns}" ${arg_value_files[@]} ${debug:+--debug} \
		2> >(grep -v \
			-e 'Error: plugin "diff" exited with error' \
			-e 'Error: identified at least one change, exiting with non-zero exit code (detailed-exitcode parameter enabled)' \
			-e 'level=DEBUG msg="plugin execution failed" pluginName=diff error="exit status 2" exitCode=2 stderr=""' >&2
			) || {
				exit_code=$?
				if [[ "${exit_code}" -eq 2 ]]; then
					echo "Changes detected, deploying ${component}${dry_run:+ (dry-run)}..."
					changed+=("${component}@${ns}")
					[[ -n "${dry_run}" ]] || helm upgrade "${component}" "${chart}" \
						--install --timeout=5m -n "${ns}" --create-namespace ${arg_value_files[@]} ${debug:+--debug} \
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