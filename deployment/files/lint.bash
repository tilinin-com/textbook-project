#!/bin/bash
set -euo pipefail

real0="$(realpath -e "${0}")"
workdir="$(dirname "${real0}")"

cd "${workdir}"

#set -x
ename="${1:-h/values/dev}"

for component in secrets migrator housekeeper workhorse gate reception swiss prometheus-config grafana-config; do
	declare -a extra_values_files=()
	for values_file in ${ename}/{all,${component}}.yaml; do
		[[ -f "${values_file}" ]] || continue
		extra_values_files+=(-f "${values_file}")
	done

	declare -a cmd=("helm" "lint" "charts/${component}" "--quiet" "${extra_values_files[@]}")

	echo + "${cmd[@]}"

	"${cmd[@]}" 2> >(grep -v 'level=INFO msg="found symbolic link in path. Contents of linked file included and used" path=')
done
echo "All components linted successfully"