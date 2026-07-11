{{- define "stdapp.main" -}}
{{-   if index .Values "deployment" -}}
{{-     if dig "enabled" false .Values.deployment -}}
{{-       include "stdapp.secrets" $ -}}
{{-       include "stdapp.deployment" $ -}}
{{-     end -}}
{{-   end -}}
{{-   if index .Values "serviceMonitor" -}}
{{-     if dig "enabled" false .Values.serviceMonitor -}}
{{-       include "stdapp.serviceMonitor" $ -}}
{{-     end -}}
{{-   end -}}
{{- end -}}