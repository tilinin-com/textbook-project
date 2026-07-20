# Synchronize image versions and env.variables into k8s/dev values
Read docker-compose.yml and for all images (except postgres):
* Find references to those images in deployment/values/dev/* and set their versions to same as currently in docker-compose.yml.
* Suggest updates for environment variables if any, bring them in chat but do not apply, allow user to handle this.