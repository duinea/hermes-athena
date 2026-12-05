#!/usr/bin/env bash
set -euo pipefail
ctx=${1:?authorized kubeadm context}
[[ "$(kubectl config current-context)" == "$ctx" ]]
k=(kubectl --context "$ctx" -n athena)
"${k[@]}" get ns athena -o name
"${k[@]}" get nodes -o 'custom-columns=NODE:.metadata.name,GPU:.status.allocatable.amd\.com/gpu'
"${k[@]}" get pod -l component=ollama -o wide
"${k[@]}" exec deploy/ollama -- bash -ec 'ls -l /dev/kfd /dev/dri/render*'
"${k[@]}" exec deploy/worker -- python -c '
from apps.athena.backend.provider import Ollama
p=Ollama()
meta=p.metadata()
output=p.extract("În 2024, organizația fictivă Atlas a semnat contractul C-12 cu instituția fictivă Lunca.")
print(meta, "claims",len(output.claims))
loaded=p.client.get("/api/ps").raise_for_status().json()["models"]
m=next(r for r in loaded if r["name"]==meta["model"])
print("model residency",m["size"],"VRAM",m["size_vram"])
if not m["size_vram"]: raise RuntimeError("zero GPU residency")'
"${k[@]}" exec deploy/ollama -- ollama ps
"${k[@]}" logs deploy/ollama | grep -Ei 'rocm|vulkan|offload|gpu|gfx1201' | tail -n 25
