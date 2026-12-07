#!/usr/bin/env bash
# Single-node lab only. Pass the built backend image digest for the inference gateways.
set -euo pipefail
cd "$(dirname "$0")/.."
context=hermes-athena-lab
[[ "$(kubectl config current-context)" == "$context" ]]
ref=${1:?backend image reference with digest}
[[ "$ref" =~ @sha256:[0-9a-f]{64}$ ]]
storage=/srv/hermes-athena/lab-gpu
install -d -m 755 "$storage/slot" "$storage/models"
for name in slot hermes athena waiting-hermes waiting-athena; do
  touch "$storage/slot/$name"
done
for app in athena hermes; do
  python3 scripts/fetch-model.py "$storage/models" --app "$app"
done
# The installed application images must include the job gate and the sources API.
for app in athena hermes; do
  kubectl --context "$context" -n "$app" exec deploy/worker -- python -c 'from packages.runtime.gpu_slot import job_slot'
done
for app in athena hermes; do
  helm upgrade "$app" "deploy/helm/$app" --kube-context "$context" -n "$app" \
    --reset-then-reuse-values --set labGpu=true --atomic --timeout 5m
  if [[ -n $(kubectl --context "$context" -n "$app" get pods -l component=ollama -o name) ]]; then
    kubectl --context "$context" -n "$app" wait --for=delete pod -l component=ollama --timeout=2m
  fi
done
helm upgrade --install lab-gpu deploy/helm/lab-gpu -n lab-gpu --create-namespace \
  --kube-context "$context" --set-string gatewayImage="$ref" --wait --timeout 5m
