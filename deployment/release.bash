#!/bin/bash

function oci_curl() {
	curl -L -Ss --retry 5 --retry-delay 5 --connect-timeout 5 -m 15 --retry-connrefused "${@}"
}

function oci_artifact_exists() {
  local repo="$1" tag="$2" proto=http http_code=""
	"${GLOBAL_INSECURE}" || proto=https
  
  http_code=$(oci_curl -o /dev/null -w "%{http_code}" \
    -H "Accept: application/vnd.oci.image.manifest.v1+json, application/vnd.docker.distribution.manifest.v2+json" \
    "${proto}://${GLOBAL_REGISTRY}/v2/${repo}/manifests/${tag}")
  
  case "${http_code}" in
    200) return 0 ;;
    404) return 1 ;;
  esac
  echo "REGISTRY_ERROR (HTTP ${http_code} where 200 or 404 expected)" >&2; exit 1
}

function helm_insecure_flag() {
	! "${GLOBAL_INSECURE}" || echo "--plain-http"
}

function helm_wrapped() {
	helm "${@}" 2> >(grep -v \
		-e 'level=INFO msg="found symbolic link in path. Contents of linked file included and used" path=' \
		>&2
		)
}

function show_usage() {
	cat <<-EOF
	Usage: ${0} [options] [chart_dir1] [chart_dir2] ...
	
	Options:
		-r, --registry <host:port> Registry to use (default: ${GLOBAL_REGISTRY})
		-i, --insecure             Use insecure registry (default: ${GLOBAL_INSECURE})
		-b, --repo-base <string>   Repository base to use (default: ${GLOBAL_CHARTS_REPO_BASE}/)
		-v, --verbose              Verbose output
		-N, --dry-run              Dry run (do not publish)
		-x, --trace                Trace execution
		-h, --help                 Show this help message and exit

	Examples:
		${0} -r docker.h.tilinin.com:5000
		${0} -r 127.0.0.1:8888 -i -b test
	EOF
}

set -eo pipefail

real0="$(realpath -e "${0}")"
appdir="$(dirname "${real0}")"
# workdir="$(pwd)"

GLOBAL_REGISTRY="registry.p.tilinin.com:8888"
GLOBAL_INSECURE=false
GLOBAL_CHARTS_REPO_BASE="textbook-charts"
GLOBAL_QUIET=true
GLOBAL_DRY_RUN=false
while [[ "${#}" -gt 0 ]]; do
	case "${1}" in
		-r|--registry) GLOBAL_REGISTRY="${2}"; shift 2;;
		-i|--insecure) GLOBAL_INSECURE=true; shift 1;;
		-b|--repo-base) GLOBAL_CHARTS_REPO_BASE="${2}"; shift 2;;
		-v|--verbose) GLOBAL_QUIET=false; shift 1;;
		-N|--dry-run) GLOBAL_DRY_RUN=true; shift 1;;
		-x|--trace) set -x; shift 1;;
		-h|--help) show_usage; exit 0;;
		*) break ;;
	esac
done

declare -a errors=()
[[ -n "${GLOBAL_REGISTRY}" ]] || errors+=("Registry is required")

for error in "${errors[@]}"; do
	echo "ERROR: ${error}" >&2
done
[[ "${#errors[@]}" -eq 0 ]] || exit 1

! ${GLOBAL_DRY_RUN} || { echo; echo "Dry run: will not publish"; echo; }
cd "${appdir}/charts"

declare -A to_publish=() as_is=()

if [[ $# -gt 0 ]]; then
	${GLOBAL_QUIET} || echo "Directories source: CLI"
	declare -a chart_dirs=("${@}")
else
	${GLOBAL_QUIET} || echo "Directories source: search in $(pwd)"
	mapfile -d '' chart_dirs < <(find . -maxdepth 1 -mindepth 1 -type d -printf '%P\0')
fi

echo; echo; echo "Chart directories inspection:";
for chart_dir in "${chart_dirs[@]}"; do
	chart_absolute_path="${appdir}/charts/${chart_dir}"
	if ${GLOBAL_QUIET}; then
		echo; echo "${chart_dir}"
	else
		echo; echo "-- ${chart_dir^^} --"
	fi
	error=$(helm_wrapped show chart "${chart_absolute_path}" 2>&1) || {
		errors+=("Directory '${chart_dir}' is not a valid Helm chart: ${error}")
		${GLOBAL_QUIET} || echo "Record error: not a chart"
		continue
	}
	chart_name="$(helm_wrapped show chart "${chart_dir}" | yq .name)"
	chart_version="$(helm_wrapped show chart "${chart_dir}" | yq .version)"
	chart_pull_repo_name="${GLOBAL_CHARTS_REPO_BASE}/${chart_name}"
	${GLOBAL_QUIET} || printf 'Local: %s:%s\n' "${chart_name}" "${chart_version}"
	
	oci_artifact_exists "${chart_pull_repo_name}" "${chart_version}" || {
		to_publish["${chart_dir}"]="${chart_version}"
		${GLOBAL_QUIET} || echo "Remote: none"
		${GLOBAL_QUIET} || echo "Queued for publication"
		continue
	}

	${GLOBAL_QUIET} || echo "Remote: ${chart_pull_repo_name}:${chart_version}"

	chart_tmp_root="$(mktemp -d --suffix="${chart_dir}")"
	chart_tmp_remote="${chart_tmp_root}/remote"
	chart_tmp_local="${chart_tmp_root}/local"
	mkdir -p "${chart_tmp_remote}" "${chart_tmp_local}"

	helm_wrapped package "${chart_dir}" --destination "${chart_tmp_root}"
	chart_package_filename="${chart_name}-${chart_version}.tgz"
	chart_tmp_package="${chart_tmp_root}/${chart_package_filename}"
	
	tar -axf "${chart_tmp_package}" -C "${chart_tmp_local}"
	${GLOBAL_QUIET} || echo "Local repacked:  ${chart_tmp_package}"

	helm_wrapped pull \
		"oci://${GLOBAL_REGISTRY}/${chart_pull_repo_name}" --version "${chart_version}" \
		--untar --untardir "${chart_tmp_remote}" $(helm_insecure_flag)
	${GLOBAL_QUIET} || echo "Remote unpacked: ${chart_tmp_remote}"


	error=$(diff -ur "${chart_tmp_remote}" "${chart_tmp_local}" 2>&1) ||
			errors+=("$(printf "Local directory '%s' and remote '%s:%s' differ:\\n${error}" \
												"${chart_dir}" "${chart_pull_repo_name}" "${chart_version}")")

	if [[ -n "${error}" ]]; then
		${GLOBAL_QUIET} || echo "Record error: local and remote differ"
	else
		as_is["${chart_dir}"]="${chart_version}"
		${GLOBAL_QUIET} || echo "Remains as is"
	fi
	rm -fr "${chart_tmp_root}"
done

echo; echo; echo "Charts remain as is : ${#as_is[*]}"
for chart_dir in "${!as_is[@]}"; do
	printf '%-20s : %s\n' "${chart_dir}" "${as_is["${chart_dir}"]}"
done

echo; echo; echo "Charts to publish : ${#to_publish[*]}"
for chart_dir in "${!to_publish[@]}"; do
	printf '%-20s : %s\n' "${chart_dir}" "${to_publish["${chart_dir}"]}"
done

if [[ "${#errors[@]}" -gt 0 ]]; then
	echo; echo; echo "Following errors occurred:"
	for error in "${errors[@]}"; do
		echo "ERROR: ${error}" >&2
	done
	exit 1
fi

echo
if ${GLOBAL_DRY_RUN}; then
	${GLOBAL_QUIET} || echo "Dry run: will not publish"
	exit 0
fi

[[ "${#to_publish[@]}" -eq 0 ]] || { echo;echo;echo;echo "Publishing charts..."; }
for chart_dir in "${!to_publish[@]}"; do
	chart_name="$(helm_wrapped show chart "${chart_dir}" | yq .name)"
	chart_version="$(helm_wrapped show chart "${chart_dir}" | yq .version)"
	chart_push_repo_name="${GLOBAL_CHARTS_REPO_BASE}"

	chart_tmp_root="$(mktemp -d --suffix="${chart_dir}")"

  echo;echo "${chart_dir} -> oci://${GLOBAL_REGISTRY}/${chart_push_repo_name}/${chart_name}:${chart_version}"

	helm_wrapped package "${chart_dir}" --destination "${chart_tmp_root}"
	chart_package_filename="${chart_name}-${chart_version}.tgz"
	chart_tmp_package="${chart_tmp_root}/${chart_package_filename}"

	${GLOBAL_DRY_RUN} || helm_wrapped push "${chart_tmp_package}" "oci://${GLOBAL_REGISTRY}/${chart_push_repo_name}" $(helm_insecure_flag)
	rm -fr "${chart_tmp_root}"
done
