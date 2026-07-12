{{- define "stdapp.main" -}}
{{-   if (.Values.job).enabled -}}
{{-     include "stdapp.secrets" $ -}}
{{-     include "stdapp.job" $ -}}
{{-   end -}}
{{-   if (.Values.deployment).enabled -}}
{{-     include "stdapp.secrets" $ -}}
{{-     include "stdapp.deployment" $ -}}
{{-   end -}}
{{-   if (.Values.serviceMonitor).enabled -}}
{{-     include "stdapp.serviceMonitor" $ -}}
{{-   end -}}
{{- end -}}