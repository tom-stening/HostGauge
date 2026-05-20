from __future__ import annotations

import importlib.util
import sys
from pathlib import Path


def _load_module():
    repo_root = Path(__file__).resolve().parent.parent
    script_path = repo_root / "scripts" / "soc2_audit_initiation_bundle.py"
    spec = importlib.util.spec_from_file_location("soc2_audit_initiation_bundle", script_path)
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def test_validate_cli_configuration_rejects_invalid_values() -> None:
    module = _load_module()

    class _Args:
        kickoff_package = 101  # type: ignore[assignment]
        controls = 202  # type: ignore[assignment]
        evidence = 303  # type: ignore[assignment]
        output_dir = 404  # type: ignore[assignment]
        audit_firm = ""
        engagement_owner = ""
        fail_on_gaps = "true"  # type: ignore[assignment]

    errors = module._validate_cli_configuration(_Args())
    assert any("--kickoff-package must be a non-empty string path" in row for row in errors)
    assert any("--controls must be a non-empty string path" in row for row in errors)
    assert any("--evidence must be a non-empty string path" in row for row in errors)
    assert any("--output-dir must be a non-empty string path" in row for row in errors)
    assert any("--audit-firm must be a non-empty string" in row for row in errors)
    assert any("--engagement-owner must be a non-empty string" in row for row in errors)
    assert any("--fail-on-gaps flag must be boolean" in row for row in errors)


def test_validate_cli_configuration_accepts_valid_values() -> None:
    module = _load_module()

    class _Args:
        kickoff_package = "kickoff.json"
        controls = "controls.json"
        evidence = "evidence.json"
        output_dir = "bundle"
        audit_firm = "TrustAudit LLP"
        engagement_owner = "Alice Security"
        fail_on_gaps = True

    assert module._validate_cli_configuration(_Args()) == []
