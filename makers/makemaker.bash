#!/bin/bash -e
real0="$(realpath -e "${0}")"
appdir="$(dirname "${real0}")"
workdir="$(pwd)"

show_help() {
	echo "Usage: ${0} <component_name1> [component_name2] ..."
	echo "Options:"
	echo "  -p|--push     Push images to the registry (default: false)"
	echo "  -v|--version  Override version for all the components (default: read from version.txt)"
	echo "  -h|--help     Show this help message"
}

push=false
while [[ "${#}" -gt 0 ]]; do
	case "${1}" in
		-p|--push) push=true; shift 1;;
		-v|--version) version="${2}"; shift 2;;
		-h|--help) show_help; exit 0;;
		*) break ;;
	esac
done

[[ "${#}" -gt 0 ]] || { show_help; exit 1; }

declare -a errors=()
for component_name in "${@}"; do
	component_dir="${appdir}/${component_name}"
	[[ -d "${component_dir}" ]] || { errors+=("Component '${component_name}' not found"); continue; }
	if [[ -z "${version}" ]]; then
		[[ -e "${component_dir}/version.txt" ]] || {
			errors+=("Component '${component_name}' has no version.txt file")
			continue
		}
		component_version="$(cat "${component_dir}/version.txt" | tr -d ' \t\r\n')"
		[[ -n "${component_version}" ]] || {
			errors+=("Component '${component_name}' has an empty version.txt file")
			continue
		}
	fi
done

for component_name in "${@}"; do
	component_dir="${appdir}/${component_name}"
	cd "${component_dir}"
	component_version="${version:-$(cat version.txt | tr -d ' \t\r\n')}"

	docker buildx bake --var "tag=${component_version}" --var "push=${push}"
done