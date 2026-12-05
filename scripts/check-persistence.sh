#!/usr/bin/env bash
# Explicitly restarts the single Oracle pod in the designated laboratory namespace.
set -euo pipefail
app=${1:?hermes or athena}
ctx=${2:?authorized upstream kubeadm context}
key=${3:?known Hermes revision ID or Athena document ID}
[[ "$app" == hermes || "$app" == athena ]]
[[ "$(kubectl config current-context)" == "$ctx" ]]
k=(kubectl --context "$ctx" -n "$app")
"${k[@]}" get ns "$app" -o name | grep -Fx "namespace/$app"
proof() {
    "${k[@]}" exec deploy/api -- python -c '
import hashlib,json,os,sys
from uuid import UUID
from packages.runtime.db import tx
key=str(UUID(sys.argv[1]))
table={"hermes":"revisions","athena":"published_docs"}[os.environ["APP"]]
with tx() as cur:
    cur.execute("select body from "+table+" where id=:1",[key])
    row=cur.fetchone()
    if not row: raise ValueError("expected document is absent")
    record=json.loads(row[0])
    digest=hashlib.sha256(record["text"].encode()).hexdigest()
    if digest!=record["text_sha256"]: raise ValueError("document hash mismatch")
    print(record["revision_id"], digest)' "$key"
}
volume=$("${k[@]}" get pvc oracle -o jsonpath='{.spec.volumeName}')
uid_before=$("${k[@]}" get pod oracle-0 -o jsonpath='{.metadata.uid}')
before=$(proof)
"${k[@]}" rollout restart statefulset/oracle
"${k[@]}" rollout status statefulset/oracle --timeout=25m
uid_after=$("${k[@]}" get pod oracle-0 -o jsonpath='{.metadata.uid}')
[[ "$uid_after" != "$uid_before" && -n "$uid_after" ]]
[[ "$volume" == "$("${k[@]}" get pvc oracle -o jsonpath='{.spec.volumeName}')" ]]
after=$(proof)
[[ "$before" == "$after" ]]
printf 'Namespace %s, PV %s, pod UID %s -> %s, revision and SHA-256 %s\n' "$app" "$volume" "$uid_before" "$uid_after" "$after"

