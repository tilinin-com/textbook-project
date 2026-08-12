#!/usr/bin/env bash
set -eo pipefail

make clean
make

docker buildx bake --var "tag=${VERSION}" --var "push=${PUSH:-false}" "${@}"