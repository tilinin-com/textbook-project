{{- define "stdapp.deployment" }}
---
apiVersion: apps/v1
kind: Deployment
metadata:
  name: {{ include "stdapp.name" $ | quote }}
  namespace: {{ .Release.Namespace | quote }}
  labels:
    app.kubernetes.io/name: {{ include "stdapp.name" $ | quote }}
    app.kubernetes.io/instance: {{ .Release.Name | quote }}
spec:
  {{- if eq .Values.deployment.scaledObject nil }}
  replicas: {{ .Values.deployment.replicas | default 1 }}
  {{- end }}
  revisionHistoryLimit: {{ .Values.deployment.revisionHistoryLimit | default 3 }}
  selector:
    matchLabels:
      app.kubernetes.io/name: {{ include "stdapp.name" $ | quote }}
      app.kubernetes.io/instance: {{ .Release.Name | quote }}
  strategy:
    type: RollingUpdate
    rollingUpdate:
      maxSurge: {{ .Values.deployment.maxSurge | default 0 }}
      maxUnavailable: {{ .Values.deployment.maxUnavailable | default 1 }}
  progressDeadlineSeconds: {{ .Values.deployment.progressDeadlineSeconds | default 300 }}
  template:
    metadata:
      labels:
        app.kubernetes.io/name: {{ include "stdapp.name" $ | quote }}
        app.kubernetes.io/instance: {{ .Release.Name | quote }}
    spec:
      enableServiceLinks: false
      {{- if ne .Values.deployment.terminationGracePeriodSeconds nil }}
      terminationGracePeriodSeconds: {{ .Values.deployment.terminationGracePeriodSeconds }}
      {{- end }}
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
          command: {{- toYaml . | nindent 12 }}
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
      containers:
        - name: {{ include "stdapp.name" $ | quote }}
          image: '{{ .Values.image.registry | default "index.docker.io" }}/{{ .Values.image.repository }}:{{ .Values.image.tag }}'
          restartPolicy: {{ .Values.deployment.restartPolicy | default "Always" }}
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
          {{- with .Values.ports }}
          ports: {{- toYaml . | nindent 12 }}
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
          {{- with .Values.startupProbe }}
          {{-   if .enabled }}
          {{-     $_ := unset . "enabled" }}
          startupProbe: {{ toYaml .  | nindent 12 }}
          {{-   end }}
          {{- end }}
          {{- with .Values.readinessProbe }}
          {{-   if .enabled }}
          {{-     $_ := unset . "enabled" }}  
          readinessProbe: {{ toYaml .  | nindent 12 }}
          {{-   end }}
          {{- end }}
          {{- with .Values.livenessProbe }}
          {{-   if .enabled }}
          {{-     $_ := unset . "enabled" }}
          livenessProbe: {{ toYaml .  | nindent 12 }}
          {{-   end }}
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
{{- end }}