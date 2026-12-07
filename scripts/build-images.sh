#!/usr/bin/env bash
# On a connected Linux build machine. OUT must be outside the repository.
set -euo pipefail
app=${1:?hermes or athena}
out=${2:?absolute directory for the software bundle}
profile=${3:-gpu}
[[ "$app" == hermes || "$app" == athena ]]
[[ "$profile" == gpu || "$profile" == cpu ]]
cd "$(dirname "$0")/.."
root=$(pwd -P)
mkdir -p "$out"
out=$(cd "$out" && pwd -P)
[[ "$out/" != "$root/"* ]] || { echo "Use an external bundle directory" >&2; exit 1; }
for tool in skopeo buildah sha256sum python3; do command -v "$tool" >/dev/null; done
bundle="$out/$app"
mkdir -p "$bundle"
inventory="$bundle/images.tsv"
: > "$inventory"
save() {
  local key=$1 source=$2 name=$3
  local archive="$bundle/$key.tar" source_digest
  source_digest=$(skopeo inspect --raw "$source" | sha256sum | cut -d' ' -f1)
  skopeo copy --override-os linux --override-arch amd64 --format oci "$source" "oci-archive:$archive:$name"
  local dest_digest
  dest_digest=$(skopeo inspect --raw "oci-archive:$archive" | sha256sum | cut -d' ' -f1)
  printf '%s\t%s\tsha256:%s\t%s\tsha256:%s\n' "$key" "$name" "$dest_digest" "$source" "$source_digest" >> "$inventory"
}
for kind in backend ui; do
  tag="localhost/$app-$kind:0.1.0"
  buildah bud --arch amd64 --format oci --build-arg "APP=$app" -f "deploy/build/Containerfile.$kind" -t "$tag" .
  key=$kind
  [[ "$kind" != backend ]] || key=api
  save "$key" "containers-storage:$tag" "$tag"
done
# Upstream manifests are referenced by digest. Archive serialization may produce a distinct digest.
oracle="container-registry.oracle.com/database/free@sha256:c4d9b15a1b2240ce90730c23ce298fcdd34f6793792c1b3849181a080009c322"
save oracle "docker://$oracle" "localhost/$app-oracle:23.26.3.0"
if [[ "$app" == hermes ]]; then
  save ollama "docker://docker.io/ollama/ollama@sha256:17c6fdf679fc5da465ac14132801be16e92d3064dd31be33a41334697729aa36" "localhost/hermes-ollama:0.30.0-cpu"
else
  buildah bud --arch amd64 --format oci -f deploy/build/Containerfile.browser -t localhost/athena-browser:0.1.0 .
  save browser containers-storage:localhost/athena-browser:0.1.0 localhost/athena-browser:0.1.0
  runtime="docker.io/ollama/ollama@sha256:2e194ba3c197745ec61985d4dbe4f09f6bbab288346ef48bb1003acbda91ee66"
  if [[ "$profile" == cpu ]]; then
    runtime="docker.io/ollama/ollama@sha256:5f7a20da9b4d42d1909b4693f90942135bcabc335ee42d529c0d143c44a92311"
  fi
  save ollama "docker://$runtime" "localhost/athena-ollama:0.15.6-$profile"
fi
python3 - "$inventory" "$bundle/images.json" <<'PY'
import json, sys
from pathlib import Path
lines = [line.split("\t") for line in Path(sys.argv[1]).read_text().splitlines()]
images = {key: name.rsplit(":", 1)[0] + "@" + digest for key,name,digest,_,_ in lines}
Path(sys.argv[2]).write_text(json.dumps({"images": images}, indent=2) + "\n")
PY
(cd "$bundle" && sha256sum -- *.tar images.json images.tsv > SHA256SUMS)
