#!/usr/bin/env python3
"""Machine-verifiable OTEL integration validation CLI (M1-I05)."""

from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
from typing import Any


def _build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        description="Validate runtime-guard OTEL integration for adoption evidence"
    )
    p.add_argument("--json", action="store_true", help="Emit JSON evidence output")
    p.add_argument(
        "--require-hooks",
        action="store_true",
        help="Exit 1 if OTEL wrapper is not installed",
    )
    p.add_argument(
        "--check-wrapper-markers",
        action="store_true",
        help="Exit 1 if OTEL wrapper marker surface is incomplete",
    )
    p.add_argument(
        "--run-id",
        default="",
        help="Optional external run identifier for cross-artifact correlation.",
    )
    return p


def _normalize_run_id(value: Any) -> str:
    if isinstance(value, str) and value.strip():
        return value.strip()
    return ""


def _validate_cli_configuration(args: argparse.Namespace) -> list[str]:
    errors: list[str] = []

    for field in ["json", "require_hooks", "check_wrapper_markers"]:
        value = getattr(args, field, False)
        if not isinstance(value, bool):
            errors.append(f"--{field.replace('_', '-')} flag must be boolean")

    run_id = getattr(args, "run_id", "")
    if not isinstance(run_id, str):
        errors.append("--run-id must be a string")

    return errors


def _strict_bool_field(
    payload: dict[str, Any],
    key: str,
    *,
    default: bool = False,
) -> tuple[bool, bool]:
    value = payload.get(key, default)
    if isinstance(value, bool):
        return value, True
    return default, False


def _safe_git_commit(repo_root: Path) -> str:
    try:
        proc = subprocess.run(
            ["git", "rev-parse", "--short", "HEAD"],
            cwd=str(repo_root),
            capture_output=True,
            text=True,
            check=False,
        )
    except Exception:
        return "unknown"
    if proc.returncode != 0:
        return "unknown"
    commit = proc.stdout.strip()
    return commit or "unknown"


def _sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _stamp_artifact_sha256(payload: dict[str, Any]) -> None:
    provenance = payload.get("provenance")
    if not isinstance(provenance, dict):
        return
    canonical_payload = json.loads(json.dumps(payload, sort_keys=True))
    canonical_provenance = canonical_payload.get("provenance")
    if isinstance(canonical_provenance, dict):
        canonical_provenance.pop("artifact_sha256", None)
        canonical_provenance.pop("signature", None)
    canonical = json.dumps(canonical_payload, sort_keys=True, separators=(",", ":"))
    provenance["artifact_sha256"] = _sha256_text(canonical)


def _build_signature_envelope(artifact_sha256: str) -> dict[str, str]:
    key_id = str(os.getenv("RUNTIME_GUARD_ARTIFACT_KEY_ID", "")).strip()
    algorithm = str(os.getenv("RUNTIME_GUARD_ARTIFACT_SIGNATURE_ALGORITHM", "")).strip()
    signature = str(os.getenv("RUNTIME_GUARD_ARTIFACT_SIGNATURE", "")).strip()
    mode = "detached" if signature else "unsigned"
    return {
        "mode": mode,
        "signed_field": "artifact_sha256",
        "signed_value": artifact_sha256,
        "algorithm": algorithm,
        "key_id": key_id,
        "signature": signature,
    }


def _extract_signature_artifact_sha256(provenance: dict[str, Any]) -> tuple[str, bool]:
    artifact_sha256 = provenance.get("artifact_sha256")
    if not isinstance(artifact_sha256, str):
        return "", False
    return artifact_sha256, True


def _check_wrapper_markers() -> dict[str, Any]:
    result: dict[str, Any] = {
        "available": False,
        "errors": [],
    }
    try:
        import runtime_guard as rg
        from runtime_guard import validate_otel_integration

        guard = rg.RuntimeGuard()
        validation = validate_otel_integration(guard, tracer=None)
        wrapper_markers, wrapper_markers_ok = _strict_bool_field(
            validation, "wrapper_markers_present"
        )
        if not wrapper_markers_ok:
            result["errors"].append("wrapper_markers_present must be boolean")
            return result
        if not wrapper_markers:
            result["errors"].append("OTEL wrapper markers are missing")
            return result
        result["available"] = True
    except Exception as exc:
        result["errors"].append(str(exc))
    return result


def main() -> int:
    try:
        args = _build_parser().parse_args()

        config_errors = _validate_cli_configuration(args)
        if config_errors:
            for row in config_errors:
                print(f"error: {row}", file=sys.stderr)
            return 2

        if not isinstance(args.json, bool):
            print("error: --json flag must be boolean", file=sys.stderr)
            return 2
        if not isinstance(args.require_hooks, bool):
            print("error: --require-hooks flag must be boolean", file=sys.stderr)
            return 2
        if not isinstance(args.check_wrapper_markers, bool):
            print("error: --check-wrapper-markers flag must be boolean", file=sys.stderr)
            return 2

        repo_root = Path(__file__).resolve().parent.parent

        report: dict[str, Any] = {
            "tool": "validate_otel_integration",
            "milestone": "M1-I05",
            "errors": [],
        }

        try:
            import runtime_guard as rg
            from runtime_guard import validate_otel_integration, collect_otel_integration_evidence

            report["runtime_guard_version"] = getattr(rg, "__version__", "unknown")
            report["api_importable"] = True
        except ImportError as exc:
            report["api_importable"] = False
            report["errors"].append(f"runtime_guard import failed: {exc}")
            if args.json:
                print(json.dumps(report, sort_keys=True))
            else:
                print(f"[FAIL] runtime_guard not importable: {exc}", file=sys.stderr)
            return 1

        try:
            guard = rg.RuntimeGuard()
            validation = validate_otel_integration(guard, tracer=None)
            evidence = collect_otel_integration_evidence(guard, tracer=None)
        except Exception as exc:
            report["validation"] = {}
            report["evidence"] = {}
            report["errors"].append(f"runtime guard validation failed: {exc}")
            if args.json:
                print(json.dumps(report, sort_keys=True))
            else:
                print(f"[FAIL] runtime guard validation failed: {exc}", file=sys.stderr)
            return 1

        report["validation"] = validation
        report["evidence"] = evidence

        wrapper_installed, wrapper_installed_ok = _strict_bool_field(validation, "wrapper_installed")
        if not wrapper_installed_ok:
            report["errors"].append("validation.wrapper_installed must be boolean")

        wrapper_markers_present, wrapper_markers_ok = _strict_bool_field(
            validation, "wrapper_markers_present"
        )
        if not wrapper_markers_ok:
            report["errors"].append("validation.wrapper_markers_present must be boolean")

        wrapper_check = {"available": True, "errors": []}
        if args.check_wrapper_markers:
            wrapper_check = _check_wrapper_markers()
            report["wrapper_check"] = wrapper_check

        failed = False
        if args.require_hooks and not wrapper_installed:
            report["errors"].append("OTEL wrapper not installed")
            failed = True

        wrapper_check_available, wrapper_check_available_ok = _strict_bool_field(
            wrapper_check, "available"
        )
        if not wrapper_check_available_ok:
            report["errors"].append("wrapper_check.available must be boolean")
            failed = True
        elif args.check_wrapper_markers and not wrapper_check_available:
            report["errors"].append("OTEL wrapper marker check failed")
            failed = True

        run_id = _normalize_run_id(args.run_id)
        if not run_id:
            run_id = f"otel-{dt.datetime.now(dt.timezone.utc).strftime('%Y%m%dT%H%M%SZ')}"

        report["run_id"] = run_id
        report["generated_at_utc"] = dt.datetime.now(dt.timezone.utc).isoformat().replace("+00:00", "Z")
        report["provenance"] = {
            "tool": report["tool"],
            "generated_at_utc": report["generated_at_utc"],
            "run_id": run_id,
            "git_commit": _safe_git_commit(repo_root),
            "script": "scripts/validate_otel_integration.py",
            "artifact_sha256": "",
        }
        _stamp_artifact_sha256(report)
        provenance = report.get("provenance")
        if isinstance(provenance, dict):
            artifact_sha256, sha_ok = _extract_signature_artifact_sha256(provenance)
            if not sha_ok:
                report["errors"].append("provenance.artifact_sha256 must be a string")
                failed = True
                artifact_sha256 = ""
            provenance["signature"] = _build_signature_envelope(artifact_sha256)

        if args.json:
            print(json.dumps(report, sort_keys=True))
        else:
            status = "PASS" if not failed else "FAIL"
            print(f"[{status}] validate_otel_integration")
            print(f"  wrapper_installed: {wrapper_installed}")
            print(f"  wrapper_markers_present: {wrapper_markers_present}")
            print(f"  run_id: {run_id}")
            for err in report["errors"]:
                print(f"  error: {err}")

        return 1 if failed else 0
    except OSError as exc:
        print(f"error: otel integration report I/O failed: {exc}", file=sys.stderr)
        return 2
    except Exception as exc:
        print(f"error: otel integration validation failed: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
