# https://docs.docker.com/build/bake/reference/
variable "tag" {
  type = string
}

variable "push" {
  type = bool
  default = false
}

group "default" {
  targets = ["image"]
}

target "image" {
  context    = "."
  dockerfile = "Dockerfile"
  tags       = ["registry.p.tilinin.com:8888/ptilin/devpi:${tag}"]
  platforms  = ["linux/amd64"]

  attest = [
    {
      type = "provenance"
      mode = "max"
      version = "v1"
    },
    {
      type = "sbom"
    }
  ]
  # https://docs.docker.com/build/exporters/
  output = [{
    type = "image"
    push = push
    # https://docs.docker.com/build/exporters/#compression
    compression = "zstd"
    compression-level = 12
    force-compression = true
    oci-mediatypes = true
  }]
}