{{- define "stdapp.pdb" }}
{{- $labels := dict
  "app.kubernetes.io/name" (include "stdapp.name" $)
  "app.kubernetes.io/instance" .Release.Name
}}
{{- $spec := mustMerge (dict "selector" (dict "matchLabels" $labels)) (.Values.pdb.spec | default dict) }}
---
apiVersion: policy/v1
kind: PodDisruptionBudget
metadata:
  name: {{ include "stdapp.name" $ | quote }}
  namespace: {{ .Release.Namespace | quote }}
  labels:
    app.kubernetes.io/name: {{ include "stdapp.name" $ | quote }}
    app.kubernetes.io/instance: {{ .Release.Name | quote }}
spec: {{ $spec | toYaml | nindent 2 }}
{{- end }}