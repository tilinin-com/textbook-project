{{- define "stdapp.main" -}}
{{-   if index .Values "deployment" | dig "enabled" false -}}
{{-     include "stdapp.deployment" . -}}
{{-   end -}}
{{-   if index .Values "one-off" | dig "enabled" false -}}
{{-     include "stdapp.one-off" . -}}
{{-   end -}}
{{- end -}}