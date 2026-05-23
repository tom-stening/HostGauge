from __future__ import annotations

import importlib.util
import json
import subprocess
import sys
from pathlib import Path


def _script_path() -> Path:
    return Path(__file__).resolve().parents[1] / "scripts" / "adoption_tracker_report.py"


def _load_module():
    script_path = _script_path()
    spec = importlib.util.spec_from_file_location("adoption_tracker_report", script_path)
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def test_tracker_report_detects_gap_when_fewer_than_five_success_teams(tmp_path: Path):
    tracker = tmp_path / "ADOPTION_TRACKER.md"
    tracker.write_text(
        "\n".join(
            [
                "# Enterprise Adoption Tracker",
                "",
                "## Tracking Fields",
                "",
                "| Team ID | Organization | Industry | Stage | Primary Use Case | Integration Mode | Start Date | Last Update | Outcome Metric | Next Action |",
                "|---|---|---|---|---|---|---|---|---|---|",
                "| T01 | Org1 | Fin | Pilot | Use case A | Library | 2026-01-01 | 2026-01-02 | Metric A | Next |",
                "| T02 | Org2 | Fin | Production | Use case B | CLI | 2026-01-01 | 2026-01-02 | Metric B | Next |",
                "| T03 | Org3 | Fin | Pilot | Use case C | Background | 2026-01-01 | 2026-01-02 | Metric C | Next |",
                "| T04 | Org4 | Fin | Discover | Use case D | Pytest | 2026-01-01 | 2026-01-02 | Metric D | Next |",
                "| T05 | Org5 | Fin | Pilot | Use case E | Audit | 2026-01-01 | 2026-01-02 | Metric E | Next |",
                "",
                "## Case Studies",
                "",
                "### T01",
                "| Metric | Before | After |",
                "|---|---|---|",
                "| m | 1 | 2 |",
                "",
            ]
        ),
        encoding="utf-8",
    )

    proc = subprocess.run(
        [
            sys.executable,
            str(_script_path()),
            "--tracker",
            str(tracker),
            "--fail-on-gaps",
        ],
        capture_output=True,
        text=True,
        check=False,
    )

    assert proc.returncode == 1
    payload = json.loads(proc.stdout)
    assert payload["criteria"]["five_teams_reached_pilot_or_production"] is False
    assert payload["all_criteria_met"] is False


def test_tracker_report_passes_when_all_criteria_met(tmp_path: Path):
    tracker = tmp_path / "ADOPTION_TRACKER.md"
    tracker.write_text(
        "\n".join(
            [
                "# Enterprise Adoption Tracker",
                "",
                "## Tracking Fields",
                "",
                "| Team ID | Organization | Industry | Stage | Primary Use Case | Integration Mode | Start Date | Last Update | Outcome Metric | Next Action |",
                "|---|---|---|---|---|---|---|---|---|---|",
                "| T01 | Org1 | Fin | Pilot | Use case A | Library | 2026-01-01 | 2026-01-02 | Metric A | Next |",
                "| T02 | Org2 | Fin | Production | Use case B | CLI | 2026-01-01 | 2026-01-02 | Metric B | Next |",
                "| T03 | Org3 | Fin | Pilot | Use case C | Background | 2026-01-01 | 2026-01-02 | Metric C | Next |",
                "| T04 | Org4 | Fin | Expanded | Use case D | Pytest | 2026-01-01 | 2026-01-02 | Metric D | Next |",
                "| T05 | Org5 | Fin | Pilot | Use case E | Audit | 2026-01-01 | 2026-01-02 | Metric E | Next |",
                "",
                "## Case Studies",
                "",
                "### T01",
                "| Metric | Before | After |",
                "|---|---|---|",
                "| m | 1 | 2 |",
                "",
                "### T02",
                "| Metric | Before | After |",
                "|---|---|---|",
                "| m | 3 | 4 |",
            ]
        ),
        encoding="utf-8",
    )

    proc = subprocess.run(
        [
            sys.executable,
            str(_script_path()),
            "--tracker",
            str(tracker),
            "--fail-on-gaps",
        ],
        capture_output=True,
        text=True,
        check=False,
    )

    assert proc.returncode == 0
    payload = json.loads(proc.stdout)
    assert payload["criteria"]["five_teams_reached_pilot_or_production"] is True
    assert payload["criteria"]["all_teams_have_use_case_mode_metric"] is True
    assert payload["criteria"]["at_least_two_case_studies_with_before_after"] is True
    assert payload["all_criteria_met"] is True


def test_tracker_report_returns_2_when_tracker_file_missing(tmp_path: Path):
    missing_tracker = tmp_path / "MISSING_ADOPTION_TRACKER.md"

    proc = subprocess.run(
        [
            sys.executable,
            str(_script_path()),
            "--tracker",
            str(missing_tracker),
        ],
        capture_output=True,
        text=True,
        check=False,
    )

    assert proc.returncode == 2
    assert "error: tracker report I/O failed:" in proc.stderr


def test_main_returns_2_when_parser_setup_raises_oserror(monkeypatch, capsys) -> None:
    module = _load_module()
    monkeypatch.setattr(
        module.argparse.ArgumentParser,
        "parse_args",
        lambda self: (_ for _ in ()).throw(OSError("bad parser")),
    )

    result_code = module.main()
    captured = capsys.readouterr()

    assert result_code == 2
    assert "error: tracker report I/O failed: bad parser" in captured.err


def test_main_returns_1_when_scorecard_builder_raises(monkeypatch, capsys) -> None:
    module = _load_module()

    class _Args:
        tracker = "ADOPTION_TRACKER.md"
        output = ""
        fail_on_gaps = False

    monkeypatch.setattr(
        module.argparse.ArgumentParser,
        "parse_args",
        lambda self: _Args(),
    )
    monkeypatch.setattr(module.Path, "read_text", lambda self, encoding="utf-8": "")
    monkeypatch.setattr(
        module,
        "build_adoption_scorecard",
        lambda *_args, **_kwargs: (_ for _ in ()).throw(RuntimeError("boom")),
    )

    result_code = module.main()
    captured = capsys.readouterr()

    assert result_code == 1
    assert "error: adoption tracker report failed: boom" in captured.err


def test_tracker_report_writes_valid_json_to_output_file(tmp_path: Path):
    tracker = tmp_path / "ADOPTION_TRACKER.md"
    output_path = tmp_path / "report.json"
    tracker.write_text(
        "\n".join(
            [
                "# Enterprise Adoption Tracker",
                "",
                "## Tracking Fields",
                "",
                "| Team ID | Organization | Industry | Stage | Primary Use Case | Integration Mode | Start Date | Last Update | Outcome Metric | Next Action |",
                "|---|---|---|---|---|---|---|---|---|---|",
                "| T01 | Org1 | Fin | Pilot | Use case A | Library | 2026-01-01 | 2026-01-02 | Metric A | Next |",
                "| T02 | Org2 | Fin | Production | Use case B | CLI | 2026-01-01 | 2026-01-02 | Metric B | Next |",
                "| T03 | Org3 | Fin | Pilot | Use case C | Background | 2026-01-01 | 2026-01-02 | Metric C | Next |",
                "| T04 | Org4 | Fin | Expanded | Use case D | Pytest | 2026-01-01 | 2026-01-02 | Metric D | Next |",
                "| T05 | Org5 | Fin | Pilot | Use case E | Audit | 2026-01-01 | 2026-01-02 | Metric E | Next |",
            ]
        ),
        encoding="utf-8",
    )

    proc = subprocess.run(
        [
            sys.executable,
            str(_script_path()),
            "--tracker",
            str(tracker),
            "--output",
            str(output_path),
        ],
        capture_output=True,
        text=True,
        check=False,
    )

    assert proc.returncode == 0
    assert proc.stdout == "", "stdout must be empty when --output is given"
    assert output_path.exists(), "output file must be created"
    written = json.loads(output_path.read_text(encoding="utf-8"))
    assert "all_criteria_met" in written
    assert "criteria" in written
