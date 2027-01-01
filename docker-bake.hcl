variable "NATIVE_BY_DIGEST" { default = "false" }
variable "TAG" { default = "dev" }
variable "REGISTRY" { default = "ghcr.io/resana-ai/ahanroba" }
variable "MIRROR" { default = "docker.io" }
variable "VERSION" { default = "dev" }
variable "REVISION" { default = "unknown" }

group "default" { targets = ["api", "search", "import", "agent", "web", "core"] }

target "_common" {
  platforms = ["linux/amd64", "linux/arm64"]
  attest    = ["type=provenance,mode=max", "type=sbom"]
  args      = { MIRROR = MIRROR, VERSION = VERSION, REVISION = REVISION }
}

target "_python" {
  inherits   = ["_common"]
  dockerfile = "deploy/docker/python.Dockerfile"
}

target "api" {
  inherits = ["_python"]
  args     = { APP = "api" }
  tags     = ["${REGISTRY}/api:${TAG}"]
}

target "search" {
  inherits = ["_python"]
  args     = { APP = "search" }
  tags     = ["${REGISTRY}/search:${TAG}"]
}

target "import" {
  inherits = ["_python"]
  args     = { APP = "import" }
  tags     = ["${REGISTRY}/import:${TAG}"]
}

target "agent" {
  inherits = ["_python"]
  args     = { APP = "agent" }
  tags     = ["${REGISTRY}/agent:${TAG}"]
}

target "web" {
  inherits   = ["_common"]
  dockerfile = "deploy/docker/next.Dockerfile"
  args       = { APP = "web" }
  tags       = NATIVE_BY_DIGEST == "true" ? [] : ["${REGISTRY}/web:${TAG}"]
}

target "core" {
  inherits   = ["_common"]
  dockerfile = "deploy/docker/core.Dockerfile"
  tags       = ["${REGISTRY}/resana-core:${TAG}"]
}
