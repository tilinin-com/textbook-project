#!/usr/bin/env bash
set -eo pipefail

SOURCE_IMAGE=registry.p.tilinin.com:8888/ecr-public/lambda/python:3.13.2026.11.05.19

declare -a args=(--set "*.args.SOURCE_IMAGE=${SOURCE_IMAGE}")

docker buildx bake --var "tag=${VERSION}" --var "push=${PUSH:-false}" "${args[@]}"