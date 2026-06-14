from __future__ import annotations

import copy
import json
import logging
import os
from dataclasses import dataclass
from pathlib import Path
from typing import Any


SENSITIVE_KEYWORDS = (
    "password",
    "token",
    "secret",
    "api_key",
    "apikey",
    "private_key",
    "credential",
)


class JsonLogFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        """Render log records as a compact JSON line."""
        payload = {
            "level": record.levelname,
            "message": record.getMessage(),
            "logger": record.name,
        }
        if hasattr(record, "extra") and isinstance(record.extra, dict):
            payload.update(record.extra)
        return json.dumps(payload, sort_keys=True)


def build_logger(verbose: bool = False) -> logging.Logger:
    """Create the shared resolver logger with JSON output formatting."""
    logger = logging.getLogger("config_resolver")
    if logger.handlers:
        return logger

    handler = logging.StreamHandler()
    handler.setFormatter(JsonLogFormatter())
    logger.addHandler(handler)
    logger.setLevel(logging.DEBUG if verbose else logging.INFO)
    return logger


def _is_sensitive_key(key: str) -> bool:
    """Return True when the key name suggests secret material."""
    lowered = key.lower()
    return any(keyword in lowered for keyword in SENSITIVE_KEYWORDS)


def mask_sensitive_data(
    data: Any,
    current_key: str | None = None,
    inherited_sensitive: bool = False,
) -> Any:
    """Recursively mask values under keys considered sensitive."""
    is_sensitive = inherited_sensitive or (
        current_key is not None and _is_sensitive_key(current_key)
    )

    if isinstance(data, dict):
        return {
            key: mask_sensitive_data(
                value,
                current_key=key,
                inherited_sensitive=is_sensitive,
            )
            for key, value in data.items()
        }

    if isinstance(data, list):
        return [
            mask_sensitive_data(
                item,
                current_key=current_key,
                inherited_sensitive=is_sensitive,
            )
            for item in data
        ]

    if is_sensitive:
        return "***MASKED***"

    return data


def deep_merge(base: dict[str, Any], override: dict[str, Any]) -> dict[str, Any]:
    """Merge two nested dictionaries with override precedence."""
    merged = copy.deepcopy(base)
    for key, value in override.items():
        if key in merged and isinstance(merged[key], dict) and isinstance(value, dict):
            merged[key] = deep_merge(merged[key], value)
        else:
            merged[key] = copy.deepcopy(value)
    return merged


def flatten_dict(data: dict[str, Any], prefix: str = "") -> dict[str, Any]:
    """Flatten nested dictionaries into dot-delimited key paths."""
    flattened: dict[str, Any] = {}
    for key, value in data.items():
        path = f"{prefix}.{key}" if prefix else key
        if isinstance(value, dict):
            flattened.update(flatten_dict(value, prefix=path))
        else:
            flattened[path] = value
    return flattened


def _parse_env_value(raw: str) -> Any:
    """Parse env var strings into simple typed Python values."""
    lowered = raw.lower()
    if lowered == "true":
        return True
    if lowered == "false":
        return False
    if lowered == "null":
        return None

    try:
        if "." in raw:
            return float(raw)
        return int(raw)
    except ValueError:
        return raw


def _set_nested_value(target: dict[str, Any], key_path: list[str], value: Any) -> None:
    """Assign a value in a dictionary using a list-based key path."""
    cursor: dict[str, Any] = target
    for key in key_path[:-1]:
        existing = cursor.get(key)
        if not isinstance(existing, dict):
            cursor[key] = {}
        cursor = cursor[key]
    cursor[key_path[-1]] = value


def load_json_file(path: Path) -> dict[str, Any]:
    """Load a JSON object from disk and validate top-level type."""
    with path.open("r", encoding="utf-8") as file_obj:
        payload = json.load(file_obj)
    if not isinstance(payload, dict):
        raise ValueError(f"Configuration at {path} must be a JSON object.")
    return payload


def load_env_overrides(prefix: str) -> dict[str, Any]:
    """Collect env variables with a prefix into nested override config."""
    overrides: dict[str, Any] = {}
    for env_key, env_value in os.environ.items():
        if not env_key.startswith(prefix):
            continue
        suffix = env_key[len(prefix) :]
        if not suffix:
            continue

        keys = [part.lower() for part in suffix.split("__") if part]
        if not keys:
            continue

        _set_nested_value(overrides, keys, _parse_env_value(env_value))
    return overrides


@dataclass
class ResolverResult:
    merged_staging: dict[str, Any]
    merged_production: dict[str, Any]
    conflicts: dict[str, dict[str, Any]]
    only_in_staging: dict[str, Any]
    only_in_production: dict[str, Any]

    def masked(self) -> dict[str, Any]:
        """Return a version of the full result with secrets masked."""
        return {
            "merged_staging": mask_sensitive_data(self.merged_staging),
            "merged_production": mask_sensitive_data(self.merged_production),
            "conflicts": mask_sensitive_data(self.conflicts),
            "only_in_staging": mask_sensitive_data(self.only_in_staging),
            "only_in_production": mask_sensitive_data(self.only_in_production),
        }


def detect_differences(
    staging: dict[str, Any],
    production: dict[str, Any],
) -> tuple[dict[str, dict[str, Any]], dict[str, Any], dict[str, Any]]:
    """Detect shared-key conflicts and environment-specific drift."""
    staging_flat = flatten_dict(staging)
    production_flat = flatten_dict(production)

    shared_keys = set(staging_flat) & set(production_flat)
    conflicts: dict[str, dict[str, Any]] = {}
    for key in sorted(shared_keys):
        if staging_flat[key] != production_flat[key]:
            conflicts[key] = {
                "staging": staging_flat[key],
                "production": production_flat[key],
            }

    only_in_staging = {
        key: staging_flat[key]
        for key in sorted(set(staging_flat) - set(production_flat))
    }
    only_in_production = {
        key: production_flat[key]
        for key in sorted(set(production_flat) - set(staging_flat))
    }

    return conflicts, only_in_staging, only_in_production


def resolve_configuration(
    staging_file: Path,
    production_file: Path,
    logger: logging.Logger,
) -> ResolverResult:
    """Load, merge, and compare staging/production configurations."""
    logger.info(
        "Loading source configurations",
        extra={
            "extra": {
                "staging_file": str(staging_file),
                "production_file": str(production_file),
            }
        },
    )

    staging_base = load_json_file(staging_file)
    production_base = load_json_file(production_file)

    logger.info(
        "Loading environment variable overrides",
        extra={
            "extra": {
                "staging_prefix": "STAGING_",
                "production_prefix": "PRODUCTION_",
            }
        },
    )
    staging_override = load_env_overrides("STAGING_")
    production_override = load_env_overrides("PRODUCTION_")

    merged_staging = deep_merge(staging_base, staging_override)
    merged_production = deep_merge(production_base, production_override)

    conflicts, only_in_staging, only_in_production = detect_differences(
        merged_staging,
        merged_production,
    )

    logger.info(
        "Configuration comparison complete",
        extra={
            "extra": {
                "conflict_count": len(conflicts),
                "staging_only_count": len(only_in_staging),
                "production_only_count": len(only_in_production),
            }
        },
    )

    return ResolverResult(
        merged_staging=merged_staging,
        merged_production=merged_production,
        conflicts=conflicts,
        only_in_staging=only_in_staging,
        only_in_production=only_in_production,
    )
