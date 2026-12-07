#!/usr/bin/env bash
set -euo pipefail
cd "${1:?verified offline platform directory}"
sha256sum --check SHA256SUMS
while IFS=$'\t' read -r archive name digest source_digest; do
  [[ "$archive" =~ ^platform-[0-9]+\.tar$ ]]
  [[ "sha256:$(skopeo inspect --raw "oci-archive:$archive" | sha256sum | cut -d' ' -f1)" == "$digest" ]]
  ctr --namespace k8s.io images import --platform linux/amd64 --base-name "${name%:*}" --digests "$archive"
  # CRI resolves tag-and-digest references by repository digest.
  target="${name%:*}@$digest"
  if ! ctr --namespace k8s.io images ls -q | grep -Fx "$target" >/dev/null; then
    ctr --namespace k8s.io images tag "$name" "$target"
  fi
  crictl inspecti "$name" >/dev/null
  timeout 15s bash -c 'until crictl inspecti "$1" >/dev/null 2>&1; do sleep 0.25; done' bash "$target" ||
    crictl inspecti "$target" >/dev/null
  printf 'Loaded %s (upstream sha256:%s)\n' "$target" "$source_digest"
done < platform.tsv
