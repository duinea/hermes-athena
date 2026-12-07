#!/usr/bin/env bash
set -euo pipefail
app=${1:?hermes or athena}
context=${2:?authorized upstream kubeadm context}
bundle=${3:?bundle images.json}
site=${4:?site values.yaml}
shift 4
[[ "$app" == hermes || "$app" == athena ]]
[[ "$(kubectl config current-context)" == "$context" ]]
kubectl --context "$context" get ns "$app" -o name | grep -Fx "namespace/$app"
chart="$(dirname "$0")/../deploy/helm/$app"
args=(--namespace "$app" -f "$site" "$@" -f "$bundle")
helm lint --strict "$chart" "${args[@]}"
helm template "$app" "$chart" --skip-tests "${args[@]}" | kubectl --context "$context" -n "$app" apply --dry-run=server -f - >/dev/null
helm upgrade --install "$app" "$chart" --kube-context "$context" "${args[@]}" --wait --wait-for-jobs --timeout 40m
