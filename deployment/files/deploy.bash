#!/bin/bash
set -eo pipefail

real0="$(realpath -s "${0}")"
workdir="$(dirname "${real0}")"

playlist_file="${workdir}/playlist.yaml"

function fetch() {
	jq --arg key "${1}" -r 'if (.[$key]|type == "array") then .[$key][] else .[$key] // empty end' <<< "${2}"
}

function has_key() {
	jq -e --arg key "${1}" -r '.[$key]|type != "null"' > /dev/null 2>&1 <<< "${2}" || return 1
}

function show_usage() {
	cat <<-EOF
	Usage: ${0} [options] [component1] [component2] ...
	
	Options:
		-n|--namespace <namespace>    Filter by namespace
		-c|--charts <charts_dir>      Charts directory
		-v|--values <values_dir>      Values directory
		-p|--playlist <playlist_file> Playlist file
		-N|--dry-run                  Dry run
		-F|--force                    Force deployment
		-d|--debug                    Helm debug output
		-x|--trace                    Trace
		--diff-context <num>          How many lines of context to show
		-h|--help                     Show this help message
	EOF
}

declare -a playlist errors changed
declare -A components_available ns_available components_filter ns_filter
dry_run=
debug=
diff_context=10
force_deployment=
while [[ "${#}" -gt 0 ]]; do
	case "${1}" in
		-c|--charts) charts_dir="${2}"; shift 2;;
		-v|--values) values_dir="${2}"; shift 2;;
		-p|--playlist) playlist_file="${2}"; shift 2;;
		-n|--namespace) ns_filter["${2}"]=1; shift 2;;
		-N|--dry-run) dry_run=1; shift 1;;
		-F|--force) force_deployment=1; shift 1;;
		-d|--debug) debug=1; shift 1;;
		-x|--trace) set -x; shift 1;;
		--diff-context) diff_context="${2}"; shift 2;;
		-h|--help) show_usage; exit 0;;
		*) break ;;
	esac
done

if ! [[ -r "${playlist_file}" ]]; then
	echo "ERROR: Playlist file not found: ${playlist_file}" >&2
	exit 1;
elif [[ "${playlist_file}" =~ \.json$ ]]; then
	config_json="$(cat "${playlist_file}" | jq .)"
elif [[ "${playlist_file}" =~ \.yaml$ ]]; then
	config_json="$(cat "${playlist_file}" | yq -ojson .)"
else
	echo "ERROR: Playlist file must be a JSON or YAML file: ${playlist_file}" >&2
	exit 1;
fi

[[ -n "${charts_dir}" ]] || {
	charts_dir="$(echo "${config_json}" | jq -r '.charts.path')"
	charts_dir="$(cd "$(dirname "${playlist_file}")"; realpath "${charts_dir}")"
}

[[ -d "${charts_dir}" ]] ||
	! echo "ERROR: Charts directory not found: ${charts_dir}" >&2 ||
	exit 1

[[ -n "${values_dir}" ]] || {
	values_dir="$(echo "${config_json}" | jq -r '.values.path')"
	values_dir="$(cd "$(dirname "${playlist_file}")"; realpath "${values_dir}")"
}

[[ -d "${values_dir}" ]] ||
	! echo "ERROR: Values directory not found: ${values_dir}" >&2 ||
	exit 1

if ! [[ -r "${playlist_file}" ]]; then
	echo "ERROR: Playlist file not found: ${playlist_file}" >&2
	exit 1;
elif [[ "${playlist_file}" =~ \.json$ ]]; then
	playlist_as_text="$(cat "${playlist_file}" | jq -c '.playlist[]')"
elif [[ "${playlist_file}" =~ \.yaml$ ]]; then
	playlist_as_text="$(cat "${playlist_file}" | yq -I0 -ojson '.playlist[]')"
else
	echo "ERROR: Playlist file must be a JSON or YAML file: ${playlist_file}" >&2
	exit 1;
fi
readarray -t playlist < <(printf '%s' "${playlist_as_text}")

for item in "${playlist[@]}"; do
	components_available["$(fetch name "${item}")"]=1
	ns_available["$(fetch ns "${item}")"]=1
done

for ns in "${!ns_filter[@]}"; do
	[[ -n "${ns_available[${ns}]}" ]] || errors+=("Unknown namespace: ${ns}")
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
		chart="${charts_dir}/$(fetch chart "${item}")"
	else
		chart="${charts_dir}/${component}"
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
			arg_value_files+=(-f "${value_file_secret_prefix}${values_dir}/${ns}/${value_file_path}")
		done < <(fetch f "${item}")
	else
		arg_value_files+=(-f "${values_dir}/${ns}/${component}.yaml")
	fi

	if [[ -n "${force_deployment}" ]]; then
		should_deploy=true
		echo "Deployment enforced for ${component}${dry_run:+ (dry-run)}..."
	else
		should_deploy=false
	fi

	if ! ${should_deploy}; then
		helm diff --detailed-exitcode ${diff_context:+ --context ${diff_context}} upgrade "${component}" "${chart}" \
			--install -n "${ns}" ${arg_value_files[@]} ${debug:+--debug} \
			2> >(grep -v \
				-e 'Error: plugin "diff" exited with error' \
				-e 'Error: identified at least one change, exiting with non-zero exit code (detailed-exitcode parameter enabled)' \
				-e 'level=DEBUG msg="plugin execution failed" pluginName=diff error="exit status 2" exitCode=2 stderr=""' >&2
				) || {
					exit_code=$?
					if [[ "${exit_code}" -eq 2 ]]; then
						should_deploy=true
						echo "Changes detected, deploying ${component}${dry_run:+ (dry-run)}..."
					else
						echo 'Error: plugin "diff" exited with error' >&2
						exit "${exit_code}"
					fi
				}
	fi

	if ${should_deploy}; then
		changed+=("${component}@${ns}")
		[[ -n "${dry_run}" ]] || helm upgrade "${component}" "${chart}" \
			--install --timeout=5m -n "${ns}" --create-namespace ${arg_value_files[@]} ${debug:+--debug} \
			2> >(grep -v \
				-e 'level=INFO msg="found symbolic link in path. Contents of linked file included and used" path=' \
				>&2
				)
	fi
done

if [[ "${#changed[@]}" -gt 0 ]]; then
	IFS=,; echo "Components deployed(${#changed[@]}${dry_run:+,dry-run}): ${changed[*]}"
else
	echo "No components deployed"
fi