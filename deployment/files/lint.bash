#!/bin/bash
set -euo pipefail

real0="$(realpath -s "${0}")"
workdir="$(dirname "${real0}")"

cd "${workdir}"
if [[ -d values ]]; then
	charts_dir="../charts"
	declare -a dirs=(.)
else
	cd ..
	charts_dir="charts"
	declare -a dirs=(a h t)
fi

for dir in "${dirs[@]}"; do
	ename="${dir}/values/dev"
	for component in secrets migrator housekeeper workhorse gate reception swiss prometheus-config grafana-config; do
		declare -a extra_values_files=()
		for values_file in ${ename}/{all,${component}}.yaml; do
			[[ -f "${values_file}" ]] || continue
			extra_values_files+=(-f "${values_file}")
		done

		declare -a cmd=("helm" "lint" "${charts_dir}/${component}" "--quiet" "${extra_values_files[@]}")

		echo + "${cmd[@]}"

		"${cmd[@]}" 2> >(grep -v 'level=INFO msg="found symbolic link in path. Contents of linked file included and used" path=')
	done
done
echo "All components linted successfully"