#!/usr/bin/env bash
# Explicitly stop/start just one application in the authorized laboratory.
set -euo pipefail
app=${1:?hermes or athena}; ctx=${2:?context}; action=${3:?start or stop}
[[ "$app" == hermes || "$app" == athena ]]
[[ "$(kubectl config current-context)" == "$ctx" ]]
k=(kubectl --context "$ctx" -n "$app")
"${k[@]}" get ns "$app" -o name | grep -Fx "namespace/$app"
apps=(deploy/api deploy/worker deploy/ui)
shared=$(helm --kube-context "$ctx" -n "$app" get values "$app" -a -o json | python3 -c 'import json,sys; print(json.load(sys.stdin).get("labGpu",False))')
[[ "$shared" == True ]] || apps+=(deploy/ollama)
case "$action" in
  stop)
    if [[ "$app" == hermes ]]; then
      "${k[@]}" patch cronjob schedule -p '{"spec":{"suspend":true}}'
      end=$((SECONDS+120))
      while [[ -n $("${k[@]}" get cronjob schedule -o jsonpath='{.status.active[*].name}') ]]; do
        (( SECONDS < end )) || { echo "An active scheduler job remains" >&2; exit 1; }
        sleep 2
      done
    fi
    "${k[@]}" scale "${apps[@]}" --replicas=0
    if [[ -n $("${k[@]}" get pod -l 'component in (api,worker,ui,ollama)' -o name) ]]; then
      "${k[@]}" wait --for=delete pod -l 'component in (api,worker,ui,ollama)' --timeout=240s
    fi
    "${k[@]}" scale statefulset/oracle --replicas=0
    if [[ -n $("${k[@]}" get pod -l component=oracle -o name) ]]; then
      "${k[@]}" wait --for=delete pod -l component=oracle --timeout=240s
    fi
    ;;
  start)
    "${k[@]}" scale statefulset/oracle --replicas=1
    "${k[@]}" rollout status statefulset/oracle --timeout=25m
    "${k[@]}" scale "${apps[@]}" --replicas=1
    for workload in "${apps[@]}"; do "${k[@]}" rollout status "$workload" --timeout=5m; done
    if [[ "$app" == hermes ]]; then "${k[@]}" patch cronjob schedule -p '{"spec":{"suspend":false}}'; fi
    ;;
  *) exit 2 ;;
esac
