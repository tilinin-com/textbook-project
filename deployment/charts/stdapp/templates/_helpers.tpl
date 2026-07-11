{{- define "stdapp.name" -}}
{{-   default .Chart.Name .Values.nameOverride }}
{{- end }}