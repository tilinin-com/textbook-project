{{- define "stdapp.main" -}}
{{-   if (.Values.job).enabled -}}
{{-     include "stdapp.secrets" $ -}}
{{-     include "stdapp.job" $ -}}
{{-   end -}}
{{-   if (.Values.deployment).enabled -}}
{{-     include "stdapp.secrets" $ -}}
{{-     include "stdapp.deployment" $ -}}
{{-     include "stdapp.scaledObject" $ -}}
{{-   end -}}
{{-   if (.Values.serviceMonitor).enabled -}}
{{-     include "stdapp.serviceMonitor" $ -}}
{{-   end -}}
{{-   if (.Values.service).enabled -}}
{{-     include "stdapp.service" $ -}}
{{-   end -}}
{{-   if (.Values.httproute).enabled -}}
{{-     include "stdapp.httproute" $ -}}
{{-   end -}}
{{-   if (.Values.ingress).enabled -}}
{{-     include "stdapp.ingress" $ -}}
{{-   end -}}
{{-   if (.Values.pdb).enabled -}}
{{-     include "stdapp.pdb" $ -}}
{{-   end -}}
{{- end -}}