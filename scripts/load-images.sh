#!/usr/bin/env bash
# Run on each intended node; containerd CRI uses namespace k8s.io.
set -euo pipefail
cd "${1:?application bundle directory}"
sha256sum --check SHA256SUMS
while IFS=$'\t' read -r key name digest source source_digest; do
  [[ "$key" =~ ^(api|ui|oracle|ollama|browser)$ ]]
  actual="sha256:$(skopeo inspect --raw "oci-archive:$key.tar" | sha256sum | cut -d' ' -f1)"
  [[ "$actual" == "$digest" ]]
  ctr --namespace k8s.io images import --platform linux/amd64 --base-name "${name%:*}" --digests "$key.tar"
  target="${name%:*}@$digest"
  # Registry-qualified digest is the exact reference used by the chart.
  if ! ctr --namespace k8s.io images ls -q | grep -Fx "$target" >/dev/null; then
    ctr --namespace k8s.io images tag "$name" "$target"
  fi
  crictl inspecti "$target" >/dev/null
  printf 'Loaded %s (source %s at %s)\n' "$target" "$source" "$source_digest"
done < images.tsv
