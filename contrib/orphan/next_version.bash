#!/bin/bash
is_semver() {
    local version="$1"

    # 1. Major, Minor, Patch (Non-negative integers, no leading zeros unless 0)
    local num='(0|[1-9][0-9]*)'

    # 2. Prerelease identifier (Numerics can't have leading zeros; must contain non-digit if zero-prefixed)
    local pre_id='(0|[1-9][0-9]*|[0-9]*[a-zA-Z-][0-9a-zA-Z-]*)'

    # 3. Build metadata identifier (Alphanumerics and hyphens; leading zeros allowed)
    local build_id='[0-9a-zA-Z-]+'

    # Full SemVer 2.0.0 Regex Pattern
    local regex="^${num}\.${num}\.${num}(-${pre_id}(\.${pre_id})*)?(\+${build_id}(\.${build_id})*)?$"

    [[ "$version" =~ $regex ]]
}
set -euo pipefail

image_repository=$1

crane ls $image_repository 