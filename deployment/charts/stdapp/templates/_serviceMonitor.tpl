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
    tsdblabel.tilinin.com/sm-job-name: {{ . | quote }}
    {{- end }}
    {{- with .Values.serviceMonitor.targetLabels }}
    {{   toYaml . | nindent 4 }}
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
  jobLabel: tsdblabel.tilinin.com/sm-job-label
  {{- end }}
  selector:
    matchLabels:
      app.kubernetes.io/name: {{ printf "%s-metrics" (include "stdapp.name" $ ) | quote }}
      app.kubernetes.io/instance: {{ .Release.Name | quote }}
  endpoints:
    - port: metrics
      path: {{ .Values.serviceMonitor.path | default "/metrics" }}
      interval: {{ .Values.serviceMonitor.interval | default "30s" }}
  {{- with .Values.serviceMonitor.targetLabels }}
  targetLabels:
    {{- range $key, $_ := . }}
    - {{ $key | quote }}
    {{- end }}
  {{- end }}
{{- end }}