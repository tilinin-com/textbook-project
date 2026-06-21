# Deployment
* investigate those securityContext:{}, podSecurityContext:{} nodeSelector: {}, affinity: {}, tolerations: [], resources: {}
* unite all charts in one bigger chart for single-command deployment. execrise deployments for individual components while entire product is still under control of super chart
* investigate chart values schema
* what will happen if we remove one secret and do helm upgrade? will secret disappear? will OTHER resource disappear?
* canary & blue/green - what is this and how this works
* all applications must obtain passwords from vault directly (using init containers), so we could avoid using secrets

# Application
* move all services to their dedicated databases (rather than use shared one)
