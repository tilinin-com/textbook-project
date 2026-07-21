# Working with schema file
## Install helm plugin
        helm plugin install https://github.com/dadav/helm-schema --verify=false

## Update reference values
Edit [values.full.yaml](./values.full.yaml) file, see [documentation](https://github.com/dadav/helm-schema).

## Generate schema file
        helm schema -f values.full.yaml -o values.full.schema.json

## Validate some file
        ln -s values.full.schema.json values.schema.json
        helm lint . -f some.extra.values.file.yaml -f and.yet.another.one.yaml
        rm values.schema.json

It is important to remove `values.schema.json` from stdapp chart. Later we will run `helm lint` and as library chart this will be inspected, and inspection will fail blaming missing image and env. If we put those env and image into values.yaml, then validate command will test values.full.yaml merged on top of values.yaml rather than reading values.full.yaml alone.