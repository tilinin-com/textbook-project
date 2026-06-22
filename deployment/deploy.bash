#!/bin/bash
#export HELM_DIFF_USE_UPGRADE_DRY_RUN=true (this is for "server-side" diff)

#helm diff --detailed-exitcode upgrade --install --namespace dev secrets charts/secrets -f values/dev/all.yaml -f secrets://values/dev/secrets.yaml
helm upgrade secrets  charts/secrets --install --timeout=1m -n dev -f values/dev/all.yaml -f secrets://values/dev/secrets.yaml --debug

helm upgrade migrator charts/migrator --install --timeout=5m -n dev -f values/dev/all.yaml -f values/dev/migrator.yaml --debug

helm upgrade housekeeper charts/housekeeper --install --timeout=5m -n dev -f values/dev/all.yaml -f values/dev/housekeeper.yaml --debug
helm upgrade workhorse charts/workhorse --install --timeout=5m -n dev -f values/dev/all.yaml -f values/dev/workhorse.yaml --debug
helm upgrade gate charts/gate --install --timeout=5m -n dev -f values/dev/all.yaml -f values/dev/gate.yaml --debug
helm upgrade reception charts/reception --install --timeout=5m -n dev -f values/dev/all.yaml -f values/dev/reception.yaml --debug

helm upgrade swiss charts/swiss --install --timeout=5m -n dev -f values/dev/all.yaml -f values/dev/swiss.yaml --debug
helm upgrade entrypoints charts/entrypoints --install --timeout=5m -n dev -f values/dev/all.yaml -f values/dev/entrypoints.yaml