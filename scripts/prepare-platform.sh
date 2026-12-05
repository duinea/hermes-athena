#!/usr/bin/env bash
# Explicit online acquisition, Linux/amd64. Keep the output with the software distribution.
set -euo pipefail
out=${1:?destination outside checkout}
profile=${2:-gpu}
[[ "$profile" == cpu || "$profile" == gpu ]]
root=$(cd "$(dirname "$0")/.." && pwd -P)
mkdir -p "$out"
out=$(cd "$out" && pwd -P)
[[ "$out/" != "$root/"* ]]
[[ "$(kubeadm version -o short)" == v1.36.1 ]]
cd "$out"
cp "$root/deploy/kubeadm/lab.yaml" kubeadm.yaml
curl -fsSLo calico.yaml https://raw.githubusercontent.com/projectcalico/calico/v3.33.1/manifests/calico.yaml
echo '3368e62807b949438842e31f46c9b6df741731b4c755d0a622dd062b2cb20495  calico.yaml' | sha256sum -c
manifests=(calico.yaml)
if [[ "$profile" == gpu ]]; then
  curl -fsSLo amd.yaml https://raw.githubusercontent.com/ROCm/k8s-device-plugin/v1.31.0.12/k8s-ds-amdgpu-dp.yaml
  echo 'b751e467feecf6118bed1de8ba80b9abff01c1f52a6b0b8f31aca3609e6e9dbd  amd.yaml' | sha256sum -c
  sed -i 's|image: rocm/k8s-device-plugin$|image: docker.io/rocm/k8s-device-plugin:1.31.0.12@sha256:6437c74f6566e5d11c20c42369fca7194315943aea91f7bd6c98de1b19caf117|' amd.yaml
  manifests+=(amd.yaml)
fi
{
  kubeadm config images list --config kubeadm.yaml
  awk '/^[ -]*image: /{print $NF}' "${manifests[@]}"
} | sort -u > platform.txt
: > platform.tsv
number=0
while read -r source; do
  [[ "$source" == */*:* && "$source" != *:latest ]]
  number=$((number+1))
  archive="platform-$number.tar"
  name=${source%@*}
  fetch_ref=$source
  if [[ "$source" == *@* ]]; then fetch_ref="${name%:*}@${source#*@}"; fi
  root_digest=$(skopeo inspect --raw "docker://$fetch_ref" | sha256sum | cut -d' ' -f1)
  skopeo copy --override-os linux --override-arch amd64 --format oci "docker://${name%:*}@sha256:$root_digest" "oci-archive:$archive:$name"
  digest="sha256:$(skopeo inspect --raw "oci-archive:$archive" | sha256sum | cut -d' ' -f1)"
  printf '%s\t%s\t%s\t%s\n' "$archive" "$name" "$digest" "$root_digest" >> platform.tsv
  # Pin the converted OCI manifest in the CNI/plugin Pod specs; kubeadm resolves its baked-in tags locally.
  python3 - "$source" "$name@$digest" "${manifests[@]}" <<'PY'
from pathlib import Path
import re, sys
source,target,*paths=sys.argv[1:]
for path in map(Path,paths):
    text=path.read_text()
    text=re.sub(r'(?m)^([ -]*image: )'+re.escape(source)+r'[ \t]*$',lambda m:m.group(1)+target,text)
    text=re.sub(r'(?m)^(\s*imagePullPolicy:) (Always|IfNotPresent)$',r'\1 Never',text)
    if path.name == "amd.yaml" and "imagePullPolicy:" not in text:
        text=text.replace("        name: amdgpu-dp-cntr","        imagePullPolicy: Never\n        name: amdgpu-dp-cntr")
    path.write_text(text)
PY
done < platform.txt
sha256sum platform-*.tar platform.tsv kubeadm.yaml "${manifests[@]}" > SHA256SUMS
