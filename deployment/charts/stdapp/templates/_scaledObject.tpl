{{- define "stdapp.scaledObject" }}
{{-   with .Values.deployment.scaledObject }}
{{-     $scaledObjectDefaults := dict
          "apiVersion" "keda.sh/v1alpha1"
          "kind" "ScaledObject"
          "metadata" (dict
            "name" (include "stdapp.name" $)
            "namespace" $.Release.Namespace
            "labels" (dict
              "app.kubernetes.io/name" (include "stdapp.name" $)
              "app.kubernetes.io/instance" $.Release.Name
            )
          )
          "spec" (dict
            "maxReplicaCount" 5
            "minReplicaCount" 1
            "scaleTargetRef" (dict
              "apiVersion" "apps/v1"
              "kind" "Deployment"
              "name" (include "stdapp.name" $)
            )
            "triggers" (list)
            "advanced" (dict)
          )
        }}
{{-     $scaledObject := mustMerge (tpl . $ | fromYaml) $scaledObjectDefaults }}
---
{{      $scaledObject | toYaml }}
{{-   end }}
{{- end }}