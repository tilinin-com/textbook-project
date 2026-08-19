{{- define "stdapp.ingress" }}
---
apiVersion: networking.k8s.io/v1
kind: Ingress
metadata:
  {{- with .Values.ingress.annotations }}
  annotations: {{ toYaml . | nindent 4 }}
  {{- end }}
  name: {{ include "stdapp.name" $ | quote }}
  namespace: {{ .Release.Namespace | quote }}
  labels:
    app.kubernetes.io/name: {{ include "stdapp.name" $ | quote }}
    app.kubernetes.io/instance: {{ .Release.Name | quote }}
spec:
  {{- with .Values.ingress.ingressClassName }}
  ingressClassName: {{ . | quote }}
  {{- end }}
  rules:
    - host: {{ .Values.ingress.hostname | quote }}
      http:
        paths:
        {{- range .Values.ingress.paths }}
          {{- if not .path }}
          {{-   printf "path is required in: %v" . | fail }}
          {{- end }}
          {{- $path_type := .pathType | default "Prefix" }}
          {{- $service_name := .serviceName | default (include "stdapp.name" $) }}
          {{- $service_port := .servicePort | default "http" | toString }}
          {{- if regexMatch "^[0-9]+$" $service_port -}}
          {{-   $service_port = dict "number" (atoi $service_port) }}
          {{- else }}
          {{-   $service_port = dict "name" $service_port }}
          {{- end }}
          - {{ nindent 12 (toYaml (dict
                  "path" .path
                  "pathType" $path_type
                  "backend" (dict
                    "service" (dict
                      "name" $service_name
                      "port" $service_port
                    )
                  )
                ))
            }}
        {{- end }}
  {{- with .Values.ingress.tls }}
  tls: {{ toYaml . | nindent 4 }}
  {{- end }}
{{- end }}