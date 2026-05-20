from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path


def _script_path() -> Path:
    return Path(__file__).resolve().parents[1] / "scripts" / "soc2_audit_initiation_bundle.py"


def test_soc2_audit_initiation_bundle_writes_outputs(tmp_path: Path):
    kickoff = tmp_path / "kickoff.json"
    controls = tmp_path / "controls.json"
    evidence = tmp_path / "evidence.json"
    output_dir = tmp_path / "bundle"

    kickoff.write_text(
        json.dumps(
            {
                "contacts": {"company": "ExampleCo"},
                "readiness_summary": {"status": "ready"},
                "open_items": [{"category": "missing_evidence", "control_id": "CC8.1"}],
            }
        ),
        encoding="utf-8",
    )
    controls.write_text(json.dumps({"CC6.1": {"implemented": True}}), encoding="utf-8")
    evidence.write_text(json.dumps({"audit_log": {"present": True}}), encoding="utf-8")

    proc = subprocess.run(
        [
            sys.executable,
            str(_script_path()),
            "--kickoff-package",
            str(kickoff),
            "--controls",
            str(controls),
            "--evidence",
            str(evidence),
            "--output-dir",
            str(output_dir),
            "--audit-firm",
            "TrustAudit LLP",
            "--engagement-owner",
            "Alice Security",
        ],
        capture_output=True,
        text=True,
        check=False,
    )

    assert proc.returncode == 0
    assert (output_dir / "soc2_engagement_letter_draft.md").exists()
    assert (output_dir / "soc2_evidence_appendix.md").exists()
    manifest_path = output_dir / "soc2_audit_initiation_manifest.json"
    assert manifest_path.exists()

    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    assert manifest["tool"] == "soc2_audit_initiation_bundle"
    assert manifest["readiness_status"] == "ready"


def test_soc2_audit_initiation_bundle_fail_on_gaps_exits_1(tmp_path: Path):
    kickoff = tmp_path / "kickoff.json"
    controls = tmp_path / "controls.json"
    evidence = tmp_path / "evidence.json"
    output_dir = tmp_path / "bundle"

    kickoff.write_text(json.dumps({"readiness_summary": {"status": "gaps-found"}}), encoding="utf-8")
    controls.write_text(json.dumps({}), encoding="utf-8")
    evidence.write_text(json.dumps({}), encoding="utf-8")

    proc = subprocess.run(
        [
            sys.executable,
            str(_script_path()),
            "--kickoff-package",
            str(kickoff),
            "--controls",
            str(controls),
            "--evidence",
            str(evidence),
            "--output-dir",
            str(output_dir),
            "--audit-firm",
            "TrustAudit LLP",
            "--engagement-owner",
            "Alice Security",
            "--fail-on-gaps",
        ],
        capture_output=True,
        text=True,
        check=False,
    )

    assert proc.returncode == 1


def test_soc2_audit_initiation_bundle_rejects_bad_cli_types(tmp_path: Path):
    kickoff = tmp_path / "kickoff.json"
    controls = tmp_path / "controls.json"
    evidence = tmp_path / "evidence.json"
    kickoff.write_text("{}\n", encoding="utf-8")
    controls.write_text("{}\n", encoding="utf-8")
    evidence.write_text("{}\n", encoding="utf-8")

    proc = subprocess.run(
        [
            sys.executable,
            str(_script_path()),
            "--kickoff-package",
            str(kickoff),
            "--controls",
            str(controls),
            "--evidence",
            str(evidence),
            "--output-dir",
            str(tmp_path / "bundle"),
            "--audit-firm",
            "",
            "--engagement-owner",
            "",
        ],
        capture_output=True,
        text=True,
        check=False,
    )

    assert proc.returncode == 2
    assert "--audit-firm must be a non-empty string" in proc.stderr
    assert "--engagement-owner must be a non-empty string" in proc.stderr
