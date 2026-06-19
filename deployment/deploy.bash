#!/bin/bash
#export HELM_DIFF_USE_UPGRADE_DRY_RUN=true (this is for "server-side" diff)

helm diff --detailed-exitcode upgrade --install --namespace dev secrets charts/secrets -f values/dev/all.yaml -f secrets://values/dev/secrets.yaml
helm upgrade --install --namespace dev secrets charts/secrets -f values/dev/all.yaml -f secrets://values/dev/secrets.yaml