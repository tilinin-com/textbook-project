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
    {{- with .Values.serviceMonitor.jobName }}
    app.kubernetes.io/sm-job-name: {{ . | quote }}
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
  {{- /* this is how you get mandatory labels for service monitor
  kubectl get prometheus -n monitoring -o jsonpath='{ .items[*].spec.serviceMonitorSelector }'|yq -P
  */}}
  {{- $labels := mustMerge  (dict "app.kubernetes.io/name" (printf "%s-metrics" (include "stdapp.name" $ ))
                                  "app.kubernetes.io/instance" .Release.Name)
                            ($.Values.serviceMonitor.labels | default (dict "release" "prometheus")) }}
  labels: {{ toYaml $labels | nindent 4 }}
spec:
  {{- with .Values.serviceMonitor.jobName }}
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