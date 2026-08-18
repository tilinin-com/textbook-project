{{- define "grafana-config.doubleCurlyOpen" -}}
{{- printf "{%s" "{" -}}
{{- end }}
{{- define "grafana-config.doubleCurlyClose" -}}
{{- printf "}%s" "}" -}}
{{- end }}
{{- define "grafana-config.doubleCurlyEnclose" -}}
{{- printf "{%s%s%s}" "{" . "}" -}}
{{- end }}