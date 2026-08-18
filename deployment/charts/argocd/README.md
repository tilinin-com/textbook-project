# Get install.yaml
        mkdir templates
        cd templates
        curl -OL https://raw.githubusercontent.com/argoproj/argo-cd/refs/tags/v3.5.1/manifests/install.yaml
        sed 's/namespace: argocd/namespace: {{ .Release.Namespace }}/' install.yaml

# Upstream chart
        mkdir charts
        cd charts
        helm repo add argocd https://argoproj.github.io/argo-helm
        helm pull argocd/argo-cd --untar
