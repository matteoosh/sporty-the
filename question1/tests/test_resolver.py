import json
from pathlib import Path

from question1.resolver import build_logger, resolve_configuration


def _write_json(path: Path, payload: dict) -> None:
    """Write a JSON payload to a fixture file path."""
    path.write_text(json.dumps(payload), encoding="utf-8")


def test_resolver_detects_conflicts_and_masks_sensitive(
    monkeypatch, tmp_path: Path
) -> None:
    """Verify conflict detection, env overrides, and secret masking."""
    staging_file = tmp_path / "staging.json"
    production_file = tmp_path / "production.json"

    _write_json(
        staging_file,
        {
            "db": {"host": "staging-db", "password": "stage-secret"},
            "feature": {"enabled": True},
        },
    )
    _write_json(
        production_file,
        {
            "db": {"host": "prod-db", "password": "prod-secret"},
            "feature": {"enabled": False},
        },
    )

    monkeypatch.setenv("STAGING_DB__HOST", "staging-override")
    monkeypatch.setenv("PRODUCTION_DB__PORT", "5432")

    result = resolve_configuration(staging_file, production_file, logger=build_logger())
    masked = result.masked()

    assert "db.host" in result.conflicts
    assert result.conflicts["db.host"]["staging"] == "staging-override"
    assert result.only_in_production["db.port"] == 5432
    assert masked["conflicts"]["db.password"]["staging"] == "***MASKED***"
