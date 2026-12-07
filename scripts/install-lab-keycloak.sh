#!/usr/bin/env bash
# Install the identity service in the connected lab. Existing database and secrets are reused.
set -euo pipefail
cd "$(dirname "$0")/.."
k=(kubectl --context hermes-athena-lab)
n=("${k[@]}" -n identity)
d=deploy/platform/lab/keycloak
"${k[@]}" create namespace identity --dry-run=client -o yaml | "${k[@]}" apply -f -
for secret in admin database; do
  if [[ -z "$("${n[@]}" get secret "$secret" --ignore-not-found -o name)" ]]; then
    openssl rand -hex 32 | tr -d '\n' | "${n[@]}" create secret generic "$secret" --from-file=password=/dev/stdin
  fi
done
# Server-side apply keeps binary assets out of the last-applied annotation.
theme() {
  "${n[@]}" create configmap "$@" --dry-run=client -o yaml | "${n[@]}" apply --server-side -f -
}
theme login-template --from-file="$d/login.ftl" --from-file="$d/login.js" --from-file="$d/theme.properties" \
  --from-file=packages/ui/theme.css --from-file=packages/ui/emblem.svg --from-file=packages/ui/fonts
for app in hermes athena; do
  theme "$app-theme" --from-file="theme.properties=$d/$app.properties" \
    --from-file="apps/$app/frontend/src/assets/portrait.webp"
done
"${n[@]}" apply -f "$d/platform.yaml"
"${n[@]}" rollout status deploy/postgres --timeout=5m
# A change in the mounted theme must also invalidate Keycloak's template and resource caches.
revision=$(sha256sum "$d"/*.properties "$d"/login.* packages/ui/{emblem.svg,theme.css} packages/ui/fonts/* \
  apps/{hermes,athena}/frontend/src/assets/portrait.webp | sha256sum | cut -d' ' -f1)
"${n[@]}" patch deploy keycloak --type=merge -p "{\"spec\":{\"template\":{\"metadata\":{\"annotations\":{\"theme-revision\":\"$revision\"}}}}}"
"${n[@]}" rollout status deploy/keycloak --timeout=6m
