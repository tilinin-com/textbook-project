{{- define "stdapp.serviceMonitor" }}
---
apiVersion: v1
kind: Service
metadata:
  name: {{ printf "%s-metrics" (include "stdapp.name" $ ) | quote }}
  namespace: {{ .Release.Namespace | quote }}
  labels:
    app.kubernetes.io/name: {{ printf "%s-metrics" (include "stdapp.name" $ ) | quote }}
    app.kubernetes.io/instance: {{ .Release.Name | quote }}
    {{- with .Values.serviceMonitor.jobLabel }}
    app.kubernetes.io/sm-job-label: {{ . | quote }}
    {{- end }}
spec:
  type: ClusterIP
  ports:
    - name: metrics
      port: 8080
      targetPort: {{ .Values.serviceMonitor.containerPort | default "http" }}
  selector:
    app.kubernetes.io/name: {{ include "stdapp.name" $ | quote }}
    app.kubernetes.io/instance: {{ .Release.Name | quote }}
---
apiVersion: monitoring.coreos.com/v1
kind: ServiceMonitor
metadata:
  name: {{ printf "%s-metrics" (include "stdapp.name" $ ) | quote }}
  namespace: {{ .Release.Namespace | quote }}
  labels:
    {{- /* this is how you get mandatory labels for service monitor
    kubectl get prometheus -n monitoring -o jsonpath='{ .items[*].spec.serviceMonitorSelector }'|yq -P
    */}}
    release: prometheus-stack
    app.kubernetes.io/name: {{ printf "%s-metrics" (include "stdapp.name" $ ) | quote }}
    app.kubernetes.io/instance: {{ .Release.Name | quote }}
spec:
  {{- with .Values.serviceMonitor.jobLabel }}
  jobLabel: app.kubernetes.io/sm-job-label
  {{- end }}
  selector:
    matchLabels:
      app.kubernetes.io/name: {{ printf "%s-metrics" (include "stdapp.name" $ ) | quote }}
      app.kubernetes.io/instance: {{ .Release.Name | quote }}
  endpoints:
  - port: metrics
    path: {{ .Values.serviceMonitor.path | default "/metrics" }}
    interval: {{ .Values.serviceMonitor.interval | default "30s" }}
{{- end }}