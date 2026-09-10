#!/bin/bash
# This file is to be installed as /usr/local/bin/helm

function main() {
	set -euo pipefail

	helm="${HELM_BUNDLE_PATH}/helm"
	cosign="${HELM_BUNDLE_PATH}/cosign"

	[[ -x "${helm}" ]] || {
		echo "Wrapper says: helm not found in bundle path: ${helm}"
		exit 1
	}

	export HELM_PLUGINS="${HELM_PLUGINS:-"${HELM_BUNDLE_PATH}/plugins"}"
	export HELM_SECRETS_BACKEND="${HELM_SECRETS_BACKEND:-sops}"
	export HELM_SECRETS_SOPS_BIN="${HELM_SECRETS_SOPS_BIN:-${HELM_BUNDLE_PATH}/sops}"

	case "${1}" in
		pull)
			if echo "${2}" | awk '
				BEGIN { ec=1 };
				{
					if ($0 ~ /^oci:\/\/([a-zA-Z0-9._-]+(:[0-9]+)?\/)*[a-zA-Z0-9._-]+(:[a-zA-Z0-9._-]+)?(@sha256:[a-fA-F0-9]{64})?$/)
					ec=0;
				}
				END { exit ec }
			'; then
				is_oci_image_chart=true
			else
				is_oci_image_chart=false
			fi

			[[ -z "${HELM_BUNDLE_ACCEPT_OCI_IMAGE_CHARTS_ONLY:-}" ]] || "${is_oci_image_chart}" || {
				echo "Error: we accept only oci:// image charts, got: ${2}"
				exit 1
			}

      [[ -n "${HELM_BUNDLE_DO_NOT_VERIFY_OCI_IMAGE_CHARTS:-}" ]] ||
			[[ -e /tmp/helm-bundle-do-not-verify-oci-image-charts-enable ]] ||
			! "${is_oci_image_chart}" || {
					if [[ -r "${HELM_BUNDLE_OCI_IMAGE_VERIFY_COSIGN_PUB_FILE}" ]]; then
						declare -a options=("${@}")
						for num in "${!options[@]}"; do
							[[ "${options[${num}]}" == "--version" ]] || continue
							version="${options[$(( ++num ))]}"
							break
						done
						[[ -n "${version}" ]] || {
							echo "Error: --version option is defined but is not followed by any value"
							exit 1
						}

						mkdir -p /tmp/cosign
						TUF_ROOT=/tmp/cosign "${cosign}" verify --key="${HELM_BUNDLE_OCI_IMAGE_VERIFY_COSIGN_PUB_FILE}" "${2##oci://}:${version}" >&2
					else
						echo "Error: file not found: ${HELM_BUNDLE_OCI_IMAGE_VERIFY_COSIGN_PUB_FILE}"
						exit 1
					fi
			}
			;;&
		template) exec "${helm}" secrets "${@}" ;;
		*) exec "${helm}" "${@}" ;;
	esac
}

if [[ -n "${HELM_BUNDLE_DEBUG:-}" ]] || [[ -e /tmp/helm-bundle-wrapper.log-enable ]]; then
	set -euo pipefail
	{
		touch /tmp/helm-bundle-wrapper.log
		tail -n "${HELM_BUNDLE_DEBUG_LOG_LENGTH:-1000}" /tmp/helm-bundle-wrapper.log > /tmp/helm-bundle-wrapper.log.tmp
		mv /tmp/helm-bundle-wrapper.log.tmp /tmp/helm-bundle-wrapper.log
	} &> /dev/null
	{ echo EXEC:; echo -n "${0}"; for arg in "${@}"; do echo -n " '${arg}'"; done; echo; } >> /tmp/helm-bundle-wrapper.log 2>&1
	set -x
	main "${@}" > >(tee -a /tmp/helm-bundle-wrapper.log) 2> >(tee -a /tmp/helm-bundle-wrapper.log >&2)
else
	main "${@}"
fi