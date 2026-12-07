#!/usr/bin/env bash
# Connected one-node lab. Application releases retain their image digests and volumes.
set -euo pipefail
cd "$(dirname "$0")/.."
context=hermes-athena-lab
k=(kubectl --context "$context")
h=(helm --kube-context "$context")
lab=deploy/platform/lab
"${k[@]}" get node raduq-pc >/dev/null
"${k[@]}" apply --server-side -f https://github.com/kubernetes-sigs/gateway-api/releases/download/v1.7.0/standard-install.yaml
"${k[@]}" wait --for=condition=Established crd/gateways.gateway.networking.k8s.io
"${k[@]}" apply -f https://raw.githubusercontent.com/rancher/local-path-provisioner/v0.0.38/deploy/local-path-storage.yaml
"${k[@]}" apply -f "$lab/storage.yaml"

release() {
  local name=$1 repo=$2 version=$3 namespace=$4
  shift 4
  "${h[@]}" upgrade --install "$name" "$name" --repo "$repo" --version "$version" \
    -n "$namespace" --create-namespace --wait --timeout 5m "$@"
}
community=https://grafana-community.github.io/helm-charts
release loki "$community" 21.6.6 monitoring -f "$lab/loki.yaml"
release prometheus https://prometheus-community.github.io/helm-charts 31.0.2 monitoring -f "$lab/prometheus.yaml"
release jaeger https://jaegertracing.github.io/helm-charts 4.20.1 monitoring
release alloy https://grafana.github.io/helm-charts 1.16.0 monitoring -f "$lab/alloy.yaml"
release grafana "$community" 14.7.1 monitoring -f "$lab/grafana.yaml" \
  --set-file "dashboards.lab.gateway.json=$lab/gateway-dashboard.json" \
  --set-file "dashboards.lab.gpu.json=$lab/gpu-dashboard.json"
release traefik https://traefik.github.io/charts 43.1.0 ingress-system --skip-crds -f "$lab/traefik.yaml"
scripts/install-lab-keycloak.sh
python3 scripts/configure-lab-realms.py
for app in hermes athena; do
  "${h[@]}" upgrade "$app" "deploy/helm/$app" -n "$app" --reset-then-reuse-values \
    --set gateway.enabled=true --set labKeycloak=true --atomic --timeout 3m
done
for service in gateway grafana; do
  install -m 644 "$lab/hermes-athena-$service.service" /etc/systemd/system/
done
systemctl daemon-reload
systemctl enable --now hermes-athena-gateway.service hermes-athena-grafana.service
