#!/bin/bash
tstart="$(date +%s)"
echo -n "Started at: "
date --date "@${tstart}"

function finish {
	tstop="$(date +%s)"
	echo -n "Finished at: "; date --date "@${tstop}"
	echo "Exec duration: $((tstop - tstart))"
}

trap finish EXIT


set -eo pipefail

real0="$(realpath -s "${0}")"
workdir="$(dirname "${real0}")"

function fetch() {
	jq --arg key "${1}" -r -c 'if (.[$key]|type == "array") then .[$key][] else .[$key] // empty end' <<< "${2}"
}

function has_key() {
	jq -e --arg key "${1}" -r '.[$key]|type != "null"' > /dev/null 2>&1 <<< "${2}" || return 1
}

function get_release_status() {
	local ns="${1}"
	local component="${2}"
	local msg
	[[ "$(declare -p helm_cmd 2>/dev/null)" =~ ^"declare -a helm_cmd" ]] || local -a helm_cmd=(helm)
	msg="$("${helm_cmd[@]}" get metadata "${component}" -n "${ns}" 2>&1)" || {
		ec=$?
		[[ "${ec}" -eq 1 ]] && [[ "${msg}" == "Error: release: not found" ]] || {
			echo "${msg}" >&2
			return "${ec}"
		}
		msg="STATUS: nonexisting"
	}
	local release_status="$(echo "${msg}" | awk '{if ($1 == "STATUS:") print $2}')"
	echo "${release_status,,}"
}

function pause() {
	local remaining="${1}"
	echo "Sleeping for ${remaining} seconds..."
	while [[ "${remaining}" -gt 0 ]]; do
		[[ "${remaining}" == "${1}" ]] ||
		  (( remaining % 10 )) ||
			 echo "Still sleeping for remaining ${remaining} seconds..."
		(( remaining-- ))
		sleep 1
	done
	echo "Waking up..."
}


function show_usage() {
	cat <<-EOF
	Usage: ${0} [options] [component1] [component2] ...
	
	Options:
		-t|--tag <tag>                Filter by tag
		-n|--namespace <namespace>    Filter by namespace
		-c|--charts <charts_dir>      Charts directory
		-v|--values <values_dir>      Values directory
		-p|--playlist <playlist_file> Playlist file
		-N|--dry-run                  Dry run
		-F|--force                    Force deployment or removal
		-d|--helm-debug               Helm debug output
		-x|--trace                    Trace
		--diff-context <num>          How many lines of context to show
		--kube-context <context>      Kubectl context
		--deploy                      Override action to deploy
		--rm                          Override action to remove
		-P|--pauses                   Keep pauses as configured
		-h|--help                     Show this help message
	EOF
}

declare -a playlist errors components_deployed components_removed
declare -A components_available ns_available tags_available
declare -A components_filter ns_filter tags_filter

while [[ "${#}" -gt 0 ]]; do
	case "${1}" in
		-h|--help) show_usage; exit 0;;
		-c|--charts) charts_dir="${2}"; shift 2;;
		-v|--values) values_dir="${2}"; shift 2;;
		-p|--playlist) playlist_file="${2}"; shift 2;;
		-n|--namespace) ns_filter["${2}"]=1; shift 2;;
		-t|--tag) tags_filter["${2}"]=1; shift 2;;
		-N|--dry-run) dry_run=1; shift 1;;
		-F|--force) force_deployment=1; shift 1;;
		-d|--helm-debug) helm_debug=1; shift 1;;
		-x|--trace) set -x; shift 1;;
		--diff-context) diff_context="${2}"; shift 2;;
		--kube-context) kube_context="${2}"; shift 2;;
		--deploy) action_override="deploy"; shift 1;;
		--rm) action_override="remove"; shift 1;;
		-P|--pauses) keep_pauses=1; shift 1;;
		*) break ;;
	esac
done

# Defaults
playlist_file="${workdir}/playlist.yaml"
dry_run="${dry_run:-}"
helm_debug="${helm_debug:-}"
diff_context="${diff_context:-10}"
force_deployment="${force_deployment:-}"
kube_context="${kube_context:-}"
keep_pauses="${keep_pauses:-}"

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

for key in options charts values playlist; do
	has_key "${key}" "${config_json}" || {
		echo "Playlist file must have [${key}] section: ${playlist_file}" >&2
		exit 1
	}
done



tmpvar="$(fetch options "${config_json}")"
[[ -n "${kube_context}" ]] || kube_context="$(fetch kube-context "${tmpvar}")"
[[ -n "${helm_debug}" ]] || helm_debug="$(fetch helm-debug "${tmpvar}")"

declare -a helm_cmd=(helm)
[[ -z "${kube_context}" ]] || helm_cmd+=("--kube-context" "${kube_context}")
[[ -z "${helm_debug}" ]] || helm_cmd+=("--debug")



[[ -n "${charts_dir}" ]] || {
	tmpvar="$(fetch charts "${config_json}")"
	charts_dir="$(fetch path "${tmpvar}")"
	[[ -n "${charts_dir}" ]] || {
		echo "Section [charts] must have non-empty [path] key: ${playlist_file}" >&2
		exit 1
	}
	charts_dir="$(cd "$(dirname "${playlist_file}")"; realpath "${charts_dir}")"
}

[[ -d "${charts_dir}" ]] ||
	! echo "ERROR: Charts directory not found: ${charts_dir}" >&2 ||
	exit 1


[[ -n "${values_dir}" ]] || {
	tmpvar="$(fetch values "${config_json}")"
	values_dir="$(fetch path "${tmpvar}")"
	[[ -n "${values_dir}" ]] || {
		echo "Section [values] must have non-empty [path] key: ${playlist_file}" >&2
		exit 1
	}
	values_dir="$(cd "$(dirname "${playlist_file}")"; realpath "${values_dir}")"
}

[[ -d "${values_dir}" ]] ||
	! echo "ERROR: Values directory not found: ${values_dir}" >&2 ||
	exit 1



tmpvar="$(fetch playlist "${config_json}")"
readarray -t playlist < <(printf '%s' "${tmpvar}")

if [[ "${action_override:-}" == remove ]] && [[ "${#playlist[@]}" -gt 1 ]]; then
	declare -a playlist_reversed=()
	for ((i=${#playlist[@]}-1; i>=0; i--)); do
		playlist_reversed+=("${playlist[${i}]}")
	done
	playlist=("${playlist_reversed[@]}")
	unset playlist_reversed
fi

for item in "${playlist[@]}"; do
	components_available["$(fetch name "${item}")"]=1
	ns_available["$(fetch ns "${item}")"]=1
	if has_key "tags" "${item}"; then
		while read -r component_tag; do
			tags_available["${component_tag}"]=1
		done < <(fetch tags "${item}")
	fi
done

for ns in "${!ns_filter[@]}"; do
	[[ -n "${ns_available[${ns}]}" ]] || errors+=("Unknown namespace: ${ns}")
done

for tag in "${!tags_filter[@]}"; do
	[[ -n "${tags_available[${tag}]}" ]] || errors+=("Unknown tag: ${tag}")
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

	[[ "${#ns_filter[@]}" -eq 0 ]] || [[ -n "${ns_filter["${ns}"]}" ]] || {
		# echo "Filtering out by ns mismatch: ${component}@${ns}"
		continue
	}
	[[ -n "${components_filter["${component}"]}" ]] || {
		# echo "Filtering out by component name mismatch: ${component}@${ns}"
		continue
	}
	if [[ "${#tags_filter[@]}" -gt 0 ]]; then
		component_tags_match=false
		if has_key "tags" "${item}"; then
			while read -r component_tag; do
				[[ -z "${tags_filter["${component_tag}"]}" ]] || {
					component_tags_match=true
					break
				}
			done < <(fetch tags "${item}")
		fi
		[[ "${component_tags_match}" == true ]] || {
			# echo "Filtering out by tags mismatch: ${component}@${ns}"
			continue
		}
	fi

	component_displayname="${component}@${ns}"

	chart="$(fetch chart "${item}")"
	chart="${charts_dir}/${chart:-${component}}"

	action="${action_override:-$(fetch action "${item}")}"
	release_status="$(get_release_status "${ns}" "${component}")"

	post_deploy_pause="$(fetch post_deploy_pause "${item}")"
	post_remove_pause="$(fetch post_remove_pause "${item}")"

	if [[ "${action}" == "remove" ]]; then
		if [[ -n "${force_deployment}" ]]; then
			echo "Remove (enforced) ${component_displayname}${dry_run:+ (dry-run)}..."
			components_removed+=("${component_displayname}")
			[[ -n "${dry_run}" ]] ||
				"${helm_cmd[@]}" uninstall "${component}" -n "${ns}" --ignore-not-found --cascade foreground --no-hooks
		else
			[[ "${release_status}" != "nonexisting" ]] || {
				echo "Remove (nonexisting) ${component_displayname}${dry_run:+ (dry-run)}..."
				continue
			}

			[[ "${release_status}" != "uninstalled" ]] || {
				echo "Remove (skipped) ${component_displayname}${dry_run:+ (dry-run)}..."
				continue
			}

			components_removed+=("${component_displayname}")
			echo "Remove (existing) ${component_displayname}${dry_run:+ (dry-run)}..."
			[[ -n "${dry_run}" ]] ||
				"${helm_cmd[@]}" uninstall "${component}" -n "${ns}" --cascade foreground --keep-history
		fi

		[[ -z "${post_remove_pause}" ]] || [[ -z "${keep_pauses}" ]] || pause "${post_remove_pause}"
		continue
	fi


	[[ "${action:-deploy}" == "deploy" ]] ||
		{ echo "Unknown action for ${component_displayname}: ${action}" >&2; exit 1; }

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
		echo "Deploy (enforced) ${component_displayname}${dry_run:+ (dry-run)}..."
	elif [[ "${release_status}" == "uninstalled" ]]; then
		should_deploy=true
		echo "Deploy (previously uninstalled) ${component_displayname}${dry_run:+ (dry-run)}..."
	else
		should_deploy=false
	fi

	if ! ${should_deploy}; then
		"${helm_cmd[@]}" \
			diff --detailed-exitcode ${diff_context:+ --context ${diff_context}} upgrade "${component}" "${chart}" \
			--install -n "${ns}" ${arg_value_files[@]} ${debug:+--debug} \
			2> >(grep -v \
				-e 'Error: plugin "diff" exited with error' \
				-e 'Error: identified at least one change, exiting with non-zero exit code (detailed-exitcode parameter enabled)' \
				-e 'level=DEBUG msg="plugin execution failed" pluginName=diff error="exit status 2" exitCode=2 stderr=""' >&2
				) || {
					exit_code=$?
					if [[ "${exit_code}" -eq 2 ]]; then
						should_deploy=true
						echo "Deploy (changed) ${component_displayname}${dry_run:+ (dry-run)}..."
					else
						echo 'Error: plugin "diff" exited with error' >&2
						exit "${exit_code}"
					fi
				}
	fi

	if ${should_deploy}; then
		components_deployed+=("${component}@${ns}")
		[[ -n "${dry_run}" ]] || "${helm_cmd[@]}" upgrade "${component}" "${chart}" \
			--install --timeout=5m -n "${ns}" --create-namespace ${arg_value_files[@]} ${debug:+--debug} \
			2> >(grep -v \
				-e 'level=INFO msg="found symbolic link in path. Contents of linked file included and used" path=' \
				>&2
				)
	else
		echo "Deploy (skipped) ${component_displayname}${dry_run:+ (dry-run)}..."
		continue
	fi

	[[ -z "${post_deploy_pause}" ]] || [[ -z "${keep_pauses}" ]] || pause "${post_deploy_pause}"
done

IFS=,
if [[ "${#components_deployed[@]}" -gt 0 ]]; then
	echo "Components deployed(${#components_deployed[@]}${dry_run:+,dry-run}): ${components_deployed[*]}"
else
	echo "No components deployed"
fi
if [[ "${#components_removed[@]}" -gt 0 ]]; then
	echo "Components removed(${#components_removed[@]}${dry_run:+,dry-run}): ${components_removed[*]}"
else
	echo "No components removed"
fi
