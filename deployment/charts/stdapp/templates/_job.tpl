{{- define "stdapp.job" }}
---
apiVersion: batch/v1
kind: Job
metadata:
  name: {{ include "stdapp.name" $ | quote }}
  namespace: {{ .Release.Namespace | quote }}
  annotations:
    helm.sh/hook: pre-install,pre-upgrade
    helm.sh/hook-delete-policy: before-hook-creation,uninstalled
    helm.sh/hook-weight: "0"
  labels:
    app.kubernetes.io/name: {{ include "stdapp.name" $ | quote }}
    app.kubernetes.io/instance: {{ .Release.Name | quote }}
spec:
  backoffLimit: {{ .Values.job.backoffLimit | default 0 }}
  activeDeadlineSeconds: {{ .Values.job.activeDeadlineSeconds | default 60 }}
  template:
    metadata:
      labels:
        app.kubernetes.io/name: {{ include "stdapp.name" $ | quote }}
        app.kubernetes.io/instance: {{ .Release.Name | quote }}
    spec:
      enableServiceLinks: false
      {{- with .Values.image.pullSecret }}
      imagePullSecrets:
        - name: {{ . | quote }}
      {{- end }}
      {{- with .Values.init }}
      {{-   if .enabled }}
      initContainers:
        - name: init
          image: '{{ .image.registry | default $.Values.image.registry | default "index.docker.io" }}/{{ .image.repository }}:{{ .image.tag }}'
          restartPolicy: {{ .restartPolicy | default "Never" }}
          imagePullPolicy: {{ .image.pullPolicy | default "IfNotPresent" }}
          {{- $combined_env := deepCopy $.Values.env | mustMergeOverwrite (dig "env" (dict) .) }}
          env:
          {{- range $key, $value := $combined_env }}
            - name: "{{ $key }}"
            {{- $value := toString $value }}
            {{- if (hasPrefix "tpl=" $value) }}
              value: {{ tpl ( $value | trimPrefix "tpl=" | quote) $ }}
            {{- else if (hasPrefix "opaque=" $value) }}
            {{- $secretName := mustRegexReplaceAll "^opaque=(.*):[^:]*$" $value "${1}" | default (include "stdapp.name" $) }}
            {{- $keyName := mustRegexReplaceAll "^opaque=.*:([^:]*)$" $value "${1}" | default $key }}
              valueFrom:
                secretKeyRef:
                  name: {{ $secretName | quote }}
                  key: {{ $keyName | quote }}
            {{- else if (hasPrefix "external=" $value) }}
              valueFrom:
                secretKeyRef:
                  name: {{ include "stdapp.name" $ | quote }}
                  key: {{ $key | quote }}
            {{- else if (hasPrefix "internal=" $value) }}
              valueFrom:
                secretKeyRef:
                  name: {{ include "stdapp.name" $ | quote }}
                  key: {{ $key | quote }}
            {{- else }}
              value: {{ $value | quote }}
            {{- end }}
          {{- end }}
          {{- with .command }}
          {{- if eq (kindOf .) "slice" }}
          command: {{ toYaml . | nindent 12 }}
          {{- else }}
          command:
            - /bin/bash
            - -c
            - {{ . | toString | quote }}
          {{- end }}
          {{- end }}
          {{- with .resources }}
          resources: {{ toYaml . | nindent 12 }}
          {{- end }}
      {{-   end }}
      {{- end }}
      restartPolicy: {{ .Values.job.restartPolicy | default "Never" }}
      containers:
        - name: {{ include "stdapp.name" $ | quote }}
          image: '{{ .Values.image.registry | default "index.docker.io" }}/{{ .Values.image.repository }}:{{ .Values.image.tag }}'
          imagePullPolicy: {{ .Values.image.pullPolicy | default "IfNotPresent" }}
          env:
          {{- range $key, $value := .Values.env }}
            - name: "{{ $key }}"
            {{- $value := toString $value }}
            {{- if (hasPrefix "tpl=" $value) }}
              value: {{ tpl ( $value | trimPrefix "tpl=" | quote) $ }}
            {{- else if (hasPrefix "opaque=" $value) }}
            {{- $secretName := mustRegexReplaceAll "^opaque=(.*):[^:]*$" $value "${1}" | default (include "stdapp.name" $) }}
            {{- $keyName := mustRegexReplaceAll "^opaque=.*:([^:]*)$" $value "${1}" | default $key }}
              valueFrom:
                secretKeyRef:
                  name: {{ $secretName | quote }}
                  key: {{ $keyName | quote }}
            {{- else if (hasPrefix "external=" $value) }}
              valueFrom:
                secretKeyRef:
                  name: {{ include "stdapp.name" $ | quote }}
                  key: {{ $key | quote }}
            {{- else if (hasPrefix "internal=" $value) }}
              valueFrom:
                secretKeyRef:
                  name: {{ include "stdapp.name" $ | quote }}
                  key: {{ $key | quote }}
            {{- else }}
              value: {{ $value | quote }}
            {{- end }}
          {{- end }}
          {{- with .Values.command }}
          {{- if eq (kindOf .) "slice" }}
          command: {{- toYaml . | nindent 12 }}
          {{- else }}
          command:
            - /bin/bash
            - -c
            - {{ . | toString | quote }}
          {{- end }}
          {{- end }}
          {{- with .Values.resources }}
          resources: {{ toYaml . | nindent 12 }}
          {{- end }}
      {{- with .Values.affinity }}
      affinity: {{ toYaml . | nindent 8 }}
      {{- end }}
      {{- with .Values.nodeSelector }}
      nodeSelector: {{ toYaml . | nindent 8 }}
      {{- end }}
      {{- with .Values.tolerations }}
      tolerations: {{ toYaml . | nindent 8 }}
      {{- end }}
      {{- with .Values.topologySpreadConstraints }}
      topologySpreadConstraints: {{ toYaml . | nindent 8 }}
      {{- end }}
---
apiVersion: v1
kind: ConfigMap
metadata:
  name: {{ printf "%s-jt" (include "stdapp.name" $) | quote }}
  namespace: {{ .Release.Namespace | quote }}
  labels:
    app.kubernetes.io/name: {{ printf "%s-jt" (include "stdapp.name" $) | quote }}
    app.kubernetes.io/instance: {{ .Release.Name | quote }}
data:
  image: {{ .Values.image.registry }}/{{ .Values.image.repository }}:{{ .Values.image.tag }}
  checksum: {{ .Values | toJson | sha256sum }}
{{- end }}