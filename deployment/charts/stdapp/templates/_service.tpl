{{- define "stdapp.service" }}
---
apiVersion: v1
kind: Service
metadata:
  name: {{ include "stdapp.name" $ | quote }}
  namespace: {{ .Release.Namespace | quote }}
  labels:
    app.kubernetes.io/name: {{ include "stdapp.name" $ | quote }}
    app.kubernetes.io/instance: {{ .Release.Name | quote }}
spec:
  type: {{ .Values.service.type | default "ClusterIP" }}
  {{- with .Values.service.ports }}
  ports: {{ toYaml . | nindent 4 }}
  {{- end }}
  selector:
    app.kubernetes.io/name: {{ include "stdapp.name" $ | quote }}
    app.kubernetes.io/instance: {{ .Release.Name | quote }}
{{- end }}