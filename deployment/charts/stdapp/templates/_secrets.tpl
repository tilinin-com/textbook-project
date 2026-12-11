{{- define "stdapp.secrets" }}
{{-   $internal_secrets := dict }}
{{-   $external_secrets := dict }}
{{-   $combined_env := deepCopy .Values.env }}
{{-   if index .Values "init" }}
{{-     $_ := mustMergeOverwrite $combined_env (dig "env" (dict) .Values.init) -}}
{{-   end }}
{{-   range $key, $value := $combined_env }}
{{-     $value := toString $value }}
{{-     if (hasPrefix "internal=" $value) }}
{{-       $_ := set $internal_secrets $key (trimPrefix "internal=" $value) }}
{{-     else if (hasPrefix "external=" $value) }}
{{-       $secretStoreName := mustRegexReplaceAll "^external=([^:/]+):/.+$" $value "${1}" }}
{{-       if eq $secretStoreName $value }}
{{-         $secretStoreName = fromJson "null" }}
{{-       end }}
{{-       $secretName := mustRegexReplaceAll "^external=([^:/]+:/)?(.+)/[^/]+$" $value "${2}" | default nil }}
{{-       $keyName := mustRegexReplaceAll "^external=.+/([^/]+)$" $value "${1}" | default $key }}
{{-       if not $secretName }}
{{          fail (cat "Invalid external secret reference: " $value) }}
{{-       end }}
{{-       $_ := set $external_secrets $key (dict "secret" $secretName "key" $keyName "secretStore" $secretStoreName) }}
{{-     end }}
{{-   end }}
{{-   if $external_secrets }}
---
apiVersion: external-secrets.io/v1
kind: ExternalSecret
metadata:
  name: {{ include "stdapp.name" . | quote }}
  namespace: {{ .Release.Namespace | quote }}
  annotations:
    helm.sh/hook: pre-install,pre-upgrade
    helm.sh/hook-delete-policy: before-hook-creation,uninstalled
    helm.sh/hook-weight: "-3"
  labels:
    app.kubernetes.io/name: {{ include "stdapp.name" . | quote }}
    app.kubernetes.io/instance: {{ .Release.Name | quote }}
spec:
  refreshInterval: {{ (.Values.externalSecrets).refreshInterval | default "5m" }}
  refreshPolicy: {{ (.Values.externalSecrets).refreshPolicy | default "Periodic" }}
  secretStoreRef:
    name: {{ ((.Values.externalSecrets).secretStoreRef).name | default "env-secret-store" }}
    kind: SecretStore
  target:
    name: {{ include "stdapp.name" . | quote }}
    creationPolicy: {{ (.Values.externalSecrets).creationPolicy | default "Owner" }}
    deletionPolicy: {{ (.Values.externalSecrets).deletionPolicy | default "Delete" }}
    immutable: {{ (.Values.externalSecrets).immutable | default false }}
    template:
      type: Opaque
      data:
        {{- range $key, $value := $internal_secrets }}
        {{ $key }}: {{ $value|quote }}
        {{- end }}
        {{- range $key, $value := $external_secrets }}
        {{ $key }}: {{ printf "{%s .%s %s}" "{" ($key|toString) "}"  | quote }}
        {{- end }}
  data:
    {{- range $key, $value := $external_secrets }}
    - secretKey: {{ $key }}
      remoteRef:
        key: {{ $value.secret }}
        property: {{ $value.key }}
        nullBytePolicy: Fail
      {{- with $value.secretStore }}
      sourceRef:
        storeRef:
          name: {{ . }}
          kind: SecretStore
      {{- end }}
    {{- end }}
{{-   else if $internal_secrets }}
---
apiVersion: v1
kind: Secret
metadata:
  name: {{ include "stdapp.name" . | quote }}
  namespace: {{ .Release.Namespace | quote }}
  annotations:
    helm.sh/hook: pre-install,pre-upgrade
    helm.sh/hook-delete-policy: before-hook-creation,uninstalled
    helm.sh/hook-weight: "-3"
  labels:
    app.kubernetes.io/name: {{ include "stdapp.name" . | quote }}
    app.kubernetes.io/instance: {{ .Release.Name | quote }}
spec:
  data:
    {{- range $key, $value := $internal_secrets }}
    {{ $key }}: {{ $value | b64enc | quote }}
    {{- end }}
{{-   end }}
{{- end }}