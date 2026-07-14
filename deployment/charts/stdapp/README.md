# Working with schema file
## Install helm plugin
        helm plugin install https://github.com/dadav/helm-schema --verify=false

## Update reference values
Edit [values.full.yaml](./values.full.yaml) file, see [documentation](https://github.com/dadav/helm-schema).

## Generate schema file
        helm schema -f values.full.yaml -o values.full.schema.json

## Validate some file
        helm lint . -f some.extra.values.file.yaml -f and.yet.another.one.yaml