{{- define "stdapp.httproute" }}
{{- $labels := dict "app.kubernetes.io/name" (include "stdapp.name" $) "app.kubernetes.io/instance" .Release.Name }}
{{- with .Values.httproute.labels }}
{{- $labels = mustMerge $labels . }}
{{- end }}
---
apiVersion: gateway.networking.k8s.io/v1
kind: HTTPRoute
metadata:
  name: {{ include "stdapp.name" $ | quote }}
  namespace: {{ .Release.Namespace | quote }}
  {{- with $labels }}
  labels: {{- toYaml . | nindent 4 }}
  {{- end }}
  {{- with .Values.httproute.annotations }}
  annotations: {{- toYaml . | nindent 4 }}
  {{- end }}
spec:
  hostnames: {{- toYaml .Values.httproute.hostnames | nindent 4 }}
  parentRefs: {{- toYaml .Values.httproute.parentRefs | nindent 4 }}
  {{- with .Values.httproute.paths }}
  rules:
    - backendRefs:
      - group: ""
        kind: Service
        {{- $service_name := $.Values.httproute.serviceName | default (include "stdapp.name" $) }}
        {{- $service_port := $.Values.httproute.servicePort | default (index $.Values.service.ports 0).port }}
        name: {{ $service_name | quote }}
        port: {{ $service_port }}
        weight: 1
      matches:
        {{- range . }}
        - path: {{ toYaml . | nindent 12 }}
        {{- end }}
  {{- end }}
{{- end }}