{{- define "pod.base" -}}
automountServiceAccountToken: false
serviceAccountName: athena
nodeSelector:
  kubernetes.io/hostname: {{ .Values.node | quote }}
securityContext:
  seccompProfile: {type: RuntimeDefault}
{{- end }}
{{- define "pod.gpuGroups" -}}
{{ include "pod.base" . }}
  supplementalGroups: {{ .Values.gpuGroups | toJson }}
{{- end }}
{{- define "pod.staticNames" -}}
dnsPolicy: None
dnsConfig:
  nameservers: ["127.0.0.1"]
hostAliases:
{{- range $name, $ip := .Values.serviceIPs }}
  - ip: {{ $ip | quote }}
    hostnames: [{{ $name | quote }}]
{{- end }}
{{- end }}
{{- define "restricted" -}}
runAsNonRoot: true
runAsUser: 10001
runAsGroup: 10001
allowPrivilegeEscalation: false
readOnlyRootFilesystem: true
capabilities: {drop: ["ALL"]}
{{- end }}
{{- define "runtime.env" -}}
envFrom:
  - configMapRef: {name: settings}
env:
  - name: DB_USER
    value: ATHENA_RUN
  - name: DB_PASSWORD
    valueFrom: {secretKeyRef: {name: {{ .Values.secrets.runtime }}, key: password}}
{{- end }}
{{- define "pod.inferenceNames" -}}
{{- $values := deepCopy .Values -}}
{{- if .Values.labGpu -}}
{{- $_ := set $values.serviceIPs "ollama" "10.96.0.42" -}}
{{- end -}}
{{ include "pod.staticNames" (dict "Values" $values) }}
{{- end }}
