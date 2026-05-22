#!/usr/bin/env python3
"""Build an SOC2 audit-initiation bundle for external auditor kickoff."""

from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def _load_json(path: Path, *, expected: str) -> dict[str, Any]:
    with path.open(encoding="utf-8") as fh:
        payload = json.load(fh)
    if not isinstance(payload, dict):
        raise ValueError(f"{expected} JSON must be an object")
    return dict(payload)


def _as_string(value: Any, *, default: str = "") -> str:
    if isinstance(value, str):
        return value
    return default


def _as_string_list(value: Any) -> list[str]:
    if not isinstance(value, list):
        return []
    out: list[str] = []
    for item in value:
        if isinstance(item, str) and item.strip():
            out.append(item)
    return out


def _validate_cli_configuration(args: argparse.Namespace) -> list[str]:
    errors: list[str] = []

    for field in ("kickoff_package", "controls", "evidence", "output_dir"):
        value = getattr(args, field, "")
        if not isinstance(value, str) or not value.strip():
            errors.append(f"--{field.replace('_', '-')} must be a non-empty string path")

    for field in ("audit_firm", "engagement_owner"):
        value = getattr(args, field, "")
        if not isinstance(value, str) or not value.strip():
            errors.append(f"--{field.replace('_', '-')} must be a non-empty string")

    fail_on_gaps = getattr(args, "fail_on_gaps", False)
    if not isinstance(fail_on_gaps, bool):
        errors.append("--fail-on-gaps flag must be boolean")

    return errors


def _readiness_status_from_kickoff(kickoff: dict[str, Any]) -> str:
    summary = kickoff.get("readiness_summary")
    if not isinstance(summary, dict):
        return ""
    return _as_string(summary.get("status"), default="")


def _build_engagement_letter(
    *,
    company: str,
    audit_firm: str,
    engagement_owner: str,
    readiness_status: str,
    open_items: list[dict[str, Any]],
) -> str:
    open_count = len(open_items)
    today = _utc_now_iso().split("T", 1)[0]
    return (
        f"# SOC2 Type II Engagement Letter Draft\n\n"
        f"Date: {today}\n\n"
        f"To: {audit_firm}\n"
        f"From: {company}\n"
        f"Owner: {engagement_owner}\n\n"
        "## Engagement Request\n\n"
        f"{company} requests initiation of a SOC2 Type II audit engagement. "
        f"Current readiness status is `{readiness_status or 'unknown'}` with {open_count} tracked open item(s).\n\n"
        "## Requested Scope\n\n"
        "- Trust Services Criteria: Security, Availability, Confidentiality\n"
        "- System boundary: runtime-guard monitoring and governance toolchain\n"
        "- Evidence period: to be agreed in kickoff meeting\n\n"
        "## Coordination\n\n"
        "- Weekly evidence review cadence\n"
        "- Named control owners for remediation tracking\n"
        "- Hash-verifiable artifact exchange\n"
    )


def _build_evidence_appendix(
    *,
    kickoff: dict[str, Any],
    controls: dict[str, Any],
    evidence: dict[str, Any],
) -> str:
    open_items = kickoff.get("open_items")
    if not isinstance(open_items, list):
        open_items = []

    controls_count = len(controls)
    evidence_count = len(evidence)

    lines: list[str] = []
    lines.append("# SOC2 Evidence Appendix")
    lines.append("")
    lines.append(f"Generated: {_utc_now_iso()}")
    lines.append("")
    lines.append("## Artifact Summary")
    lines.append("")
    lines.append(f"- Controls entries: {controls_count}")
    lines.append(f"- Evidence entries: {evidence_count}")
    lines.append(f"- Open readiness items: {len(open_items)}")
    lines.append("")
    lines.append("## Open Readiness Items")
    lines.append("")

    if not open_items:
        lines.append("- None")
    else:
        for row in open_items:
            if not isinstance(row, dict):
                continue
            category = _as_string(row.get("category"), default="unknown")
            control_id = _as_string(row.get("control_id"), default="unknown")
            action = _as_string(row.get("action"), default="")
            lines.append(f"- {category} | {control_id} | {action}")

    lines.append("")
    lines.append("## Controls Included")
    lines.append("")
    if not controls:
        lines.append("- None")
    else:
        for control_id in sorted(str(k) for k in controls.keys()):
            lines.append(f"- {control_id}")

    lines.append("")
    lines.append("## Evidence Included")
    lines.append("")
    if not evidence:
        lines.append("- None")
    else:
        for evidence_id in sorted(str(k) for k in evidence.keys()):
            lines.append(f"- {evidence_id}")

    lines.append("")
    return "\n".join(lines)


def _build_manifest(
    *,
    kickoff: dict[str, Any],
    controls: dict[str, Any],
    evidence: dict[str, Any],
    output_dir: Path,
) -> dict[str, Any]:
    status = _readiness_status_from_kickoff(kickoff)
    open_items = kickoff.get("open_items")
    open_count = len(open_items) if isinstance(open_items, list) else 0
    return {
        "tool": "soc2_audit_initiation_bundle",
        "generated_at_utc": _utc_now_iso(),
        "readiness_status": status,
        "open_item_count": open_count,
        "controls_count": len(controls),
        "evidence_count": len(evidence),
        "outputs": {
            "engagement_letter": str(output_dir / "soc2_engagement_letter_draft.md"),
            "evidence_appendix": str(output_dir / "soc2_evidence_appendix.md"),
            "manifest": str(output_dir / "soc2_audit_initiation_manifest.json"),
        },
    }


def main() -> int:
    try:
        parser = argparse.ArgumentParser(
            description="Build SOC2 audit-initiation bundle from kickoff + evidence artifacts"
        )
        parser.add_argument("--kickoff-package", required=True, help="Path to kickoff package JSON")
        parser.add_argument("--controls", required=True, help="Path to controls catalog JSON")
        parser.add_argument("--evidence", required=True, help="Path to evidence catalog JSON")
        parser.add_argument("--output-dir", required=True, help="Directory for generated bundle files")
        parser.add_argument("--audit-firm", required=True, help="Target external audit firm name")
        parser.add_argument("--engagement-owner", required=True, help="Owner coordinating engagement")
        parser.add_argument(
            "--fail-on-gaps",
            action="store_true",
            help="Exit 1 when readiness status from kickoff package is not 'ready'",
        )

        args = parser.parse_args()

        config_errors = _validate_cli_configuration(args)
        if config_errors:
            for row in config_errors:
                print(f"error: {row}", file=sys.stderr)
            return 2

        try:
            kickoff = _load_json(Path(args.kickoff_package), expected="kickoff-package")
            controls = _load_json(Path(args.controls), expected="controls")
            evidence = _load_json(Path(args.evidence), expected="evidence")
        except ValueError as exc:
            print(f"error: {exc}", file=sys.stderr)
            return 2

        status = _readiness_status_from_kickoff(kickoff)
        if args.fail_on_gaps and status.strip().lower() != "ready":
            return 1

        company = "unknown-company"
        contacts = kickoff.get("contacts")
        if isinstance(contacts, dict):
            company = _as_string(contacts.get("company"), default="unknown-company")

        open_items = kickoff.get("open_items")
        open_item_rows: list[dict[str, Any]] = []
        if isinstance(open_items, list):
            for row in open_items:
                if isinstance(row, dict):
                    open_item_rows.append(row)

        output_dir = Path(args.output_dir)
        output_dir.mkdir(parents=True, exist_ok=True)

        engagement_letter = _build_engagement_letter(
            company=company,
            audit_firm=args.audit_firm.strip(),
            engagement_owner=args.engagement_owner.strip(),
            readiness_status=status,
            open_items=open_item_rows,
        )
        evidence_appendix = _build_evidence_appendix(
            kickoff=kickoff,
            controls=controls,
            evidence=evidence,
        )
        manifest = _build_manifest(
            kickoff=kickoff,
            controls=controls,
            evidence=evidence,
            output_dir=output_dir,
        )

        (output_dir / "soc2_engagement_letter_draft.md").write_text(
            engagement_letter + "\n", encoding="utf-8"
        )
        (output_dir / "soc2_evidence_appendix.md").write_text(evidence_appendix + "\n", encoding="utf-8")
        (output_dir / "soc2_audit_initiation_manifest.json").write_text(
            json.dumps(manifest, indent=2, sort_keys=True) + "\n",
            encoding="utf-8",
        )

        return 0
    except OSError as exc:
        print(f"error: audit initiation bundle I/O failed: {exc}", file=sys.stderr)
        return 2
    except Exception as exc:
        print(f"error: audit initiation bundle failed: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
