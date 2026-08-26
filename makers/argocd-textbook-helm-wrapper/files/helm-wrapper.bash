#!/bin/bash
# This file is to be installed as /usr/local/bin/helm

function main() {
	set -euo pipefail

	helm="${HELM_BUNDLE_PATH}/helm"

	[[ -x "${helm}" ]] || {
		echo "Wrapper says: helm not found in bundle path: ${helm}"
		exit 1
	}

	export HELM_PLUGINS="${HELM_PLUGINS:-"${HELM_BUNDLE_PATH}/plugins"}"
	export HELM_SECRETS_BACKEND="${HELM_SECRETS_BACKEND:-sops}"
	export HELM_SECRETS_SOPS_BIN="${HELM_SECRETS_SOPS_BIN:-${HELM_BUNDLE_PATH}/sops}"

	case "${1}" in
		template) exec "${helm}" secrets "${@}" ;;
		*) exec "${helm}" "${@}" ;;
	esac
}

if [[ -n "${HELM_BUNDLE_DEBUG:-}" ]] || [[ -e /tmp/helm-bundle-wrapper.log-enable ]]; then
	set -xeuo pipefail
	touch /tmp/helm-bundle-wrapper.log
	tail -n "${HELM_BUNDLE_DEBUG_LOG_LENGTH:-1000}" /tmp/helm-bundle-wrapper.log > /tmp/helm-bundle-wrapper.log.tmp
	mv /tmp/helm-bundle-wrapper.log.tmp /tmp/helm-bundle-wrapper.log
	main "${@}" > >(tee -a /tmp/helm-bundle-wrapper.log) 2> >(tee -a /tmp/helm-bundle-wrapper.log >&2)
else
	main "${@}"
fi