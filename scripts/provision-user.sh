#!/usr/bin/env bash
# Interactive owner session, short lived. Password input goes straight to getpass().
set -euo pipefail
app=${1:?hermes or athena}; context=${2:?authorized context}; username=${3:?username}; role=${4:?role}
[[ "$app" == hermes || "$app" == athena ]]
[[ "$(kubectl config current-context)" == "$context" ]]
k=(kubectl --context "$context" -n "$app")
"${k[@]}" get ns "$app" -o name | grep -Fx "namespace/$app"
# Reuse the migration Job's owner container spec, excluding its privileged init container.
job=$("${k[@]}" get job -l "" -o json | python3 -c 'import json,sys; print(sorted((i for i in json.load(sys.stdin)["items"] if i["metadata"]["name"].startswith("migrate-")), key=lambda i:i["metadata"]["creationTimestamp"])[-1]["metadata"]["name"])')
pod=$("${k[@]}" get job "$job" -o json | python3 -c '
import json,sys
job=json.load(sys.stdin)
spec=job["spec"]["template"]["spec"]
spec.pop("initContainers",None)
container=spec["containers"][0]
container["command"]=["sleep","600"]
print(json.dumps({"apiVersion":"v1","kind":"Pod","metadata":{"generateName":"account-","labels":{"component":"migration"}},"spec":spec}))
' | "${k[@]}" create -f - -o name)
trap '"${k[@]}" delete "$pod" --wait=false >/dev/null' EXIT
"${k[@]}" wait --for=condition=Ready --timeout=90s "$pod"
"${k[@]}" exec -it "$pod" -- python -m packages.runtime.users "$username" "$role"
