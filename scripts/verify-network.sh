#!/usr/bin/env bash
# Run only against the isolated test laboratory with both releases healthy.
set -euo pipefail
context=${1:?authorized context}
[[ "$(kubectl config current-context)" == "$context" ]]
k=(kubectl --context "$context")
for app in hermes athena; do
  "${k[@]}" get ns "$app" -o name
  "${k[@]}" -n "$app" rollout status deploy/api --timeout=60s
  "${k[@]}" -n "$app" rollout status statefulset/oracle --timeout=60s
done
gpu_ns=athena
gpu_deploy=ollama
gpu_svc=ollama
if [[ "$(helm --kube-context "$context" -n athena get values athena -a -o json | python3 -c 'import json,sys; print(json.load(sys.stdin).get("labGpu",False))')" == True ]]; then
  gpu_ns=lab-gpu
  gpu_deploy=inference
  gpu_svc=athena
fi
"${k[@]}" -n "$gpu_ns" rollout status "deploy/$gpu_deploy" --timeout=60s
ipof() { "${k[@]}" -n "$1" get svc "$2" -o jsonpath='{.spec.clusterIP}'; }
probe() {
  local ns=$1 role=$2 mode=$3 host=$4 port=$5
  "${k[@]}" -n "$ns" exec "deploy/$role" -- python -c '
import socket, sys
mode,host,port=sys.argv[1:]
try:
    with socket.create_connection((host,int(port)),3): pass
except OSError:
    if mode=="allow": raise
else:
    if mode=="deny": raise RuntimeError("unexpected egress")
print(mode,host,port)
' "$mode" "$host" "$port"
}
probe hermes worker allow "$(ipof hermes oracle)" 1521
probe athena worker allow "$(ipof athena oracle)" 1521
probe athena worker allow "$(ipof "$gpu_ns" "$gpu_svc")" 11434
probe hermes worker deny "$(ipof athena api)" 8000
probe hermes worker deny "$(ipof athena oracle)" 1521
probe hermes worker deny "$(ipof "$gpu_ns" "$gpu_svc")" 11434
if [[ "$gpu_ns" == lab-gpu ]]; then
  probe hermes worker allow "$(ipof lab-gpu hermes)" 11434
  probe athena worker deny "$(ipof lab-gpu hermes)" 11434
fi
probe athena worker deny "$(ipof hermes api)" 8000
probe athena worker deny "$(ipof hermes oracle)" 1521
for role in worker api; do
  probe athena "$role" deny 1.1.1.1 443
  "${k[@]}" -n athena exec "deploy/$role" -- python -c 'import socket
try: socket.getaddrinfo("example.com",443)
except socket.gaierror: pass
else: raise RuntimeError("external resolution reachable")'
done
# Exercise the inference process network namespace using the image's Bash.
"${k[@]}" -n "$gpu_ns" exec "deploy/$gpu_deploy" -c ollama -- bash -ec '
command -v timeout
command -v getent
timeout 5 bash -c "exec 3<>/dev/tcp/127.0.0.1/11434"
if timeout 5 bash -c "exec 3<>/dev/tcp/1.1.1.1/443"; then
    echo "Unexpected Ollama pod egress" >&2
    exit 1
fi
if getent ahostsv4 example.com; then
    echo "Unexpected external name resolution in Ollama pod" >&2
    exit 1
fi'
helm --kube-context "$context" -n athena test athena --logs
