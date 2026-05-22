"""YAML parsing wrapper that raises ValidationError on malformed input."""

from __future__ import annotations

import yaml


class ValidationError(ValueError):
    """Surfaced to clients as a 400."""


def parse_yaml_bytes(blob: bytes) -> dict:
    try:
        doc = yaml.safe_load(blob)
    except yaml.YAMLError as exc:
        raise ValidationError(f"malformed YAML: {exc}") from exc
    if not isinstance(doc, dict):
        raise ValidationError(
            f"top-level YAML document must be a mapping, got {type(doc).__name__}"
        )
    return doc
