#!/usr/bin/env bash
# Fresh development namespace. Existing secrets are never overwritten.
set -euo pipefail
app=${1:?hermes or athena}; context=${2:?authorized context}; keyfile=${3:?PEM path}; keyid=${4:-dev-1}
[[ "$app" == hermes || "$app" == athena ]]
[[ "$(kubectl config current-context)" == "$context" ]]
[[ "$keyid" =~ ^[a-zA-Z0-9][a-zA-Z0-9_-]{0,62}$ ]]
k=(kubectl --context "$context" -n "$app")
"${k[@]}" get ns "$app" -o name | grep -Fx "namespace/$app"
if [[ "$app" == athena ]]; then
  grep -q '^-----BEGIN PUBLIC KEY-----' "$keyfile"
else
  grep -q '^-----BEGIN PRIVATE KEY-----' "$keyfile"
fi
for secret in oracle-admin oracle-owner oracle-runtime; do
  existing=$("${k[@]}" get secret "$secret" --ignore-not-found -o name)
  if [[ -z "$existing" ]]; then
    python3 -c 'import secrets,sys;sys.stdout.write("Aa1"+secrets.token_hex(12))' | "${k[@]}" create secret generic "$secret" --from-file=password=/dev/stdin
  fi
done
if [[ -z $("${k[@]}" get secret transfer-keys --ignore-not-found -o name) ]]; then
  "${k[@]}" create secret generic transfer-keys "--from-file=$keyid.pem=$keyfile"
fi
