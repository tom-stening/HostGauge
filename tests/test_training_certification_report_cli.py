from __future__ import annotations

import importlib.util
import json
import subprocess
import sys
from pathlib import Path


def _script_path() -> Path:
    return Path(__file__).resolve().parents[1] / "scripts" / "training_certification_report.py"


def _load_module():
    script_path = _script_path()
    spec = importlib.util.spec_from_file_location("training_certification_report", script_path)
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def test_training_report_fail_on_gaps_exits_1(tmp_path: Path):
    attendees = tmp_path / "attendees.json"
    attendees.write_text(
        json.dumps(
            [
                {
                    "name": "alice",
                    "labs_completed": 5,
                    "capstone_submitted": True,
                    "framework_demo": True,
                    "automation_demo": True,
                    "assessment_score": 85,
                },
                {
                    "name": "bob",
                    "labs_completed": 4,
                    "capstone_submitted": True,
                    "framework_demo": True,
                    "automation_demo": True,
                    "assessment_score": 90,
                },
            ]
        ),
        encoding="utf-8",
    )

    proc = subprocess.run(
        [
            sys.executable,
            str(_script_path()),
            "--attendees",
            str(attendees),
            "--fail-on-gaps",
        ],
        capture_output=True,
        text=True,
        check=False,
    )

    assert proc.returncode == 1
    payload = json.loads(proc.stdout)
    assert payload["all_certified"] is False
    assert payload["failed_attendees"] == 1


def test_training_report_passes_when_all_certified(tmp_path: Path):
    attendees = tmp_path / "attendees.json"
    attendees.write_text(
        json.dumps(
            [
                {
                    "name": "alice",
                    "labs_completed": 5,
                    "capstone_submitted": True,
                    "framework_demo": True,
                    "automation_demo": True,
                    "assessment_score": 85,
                },
                {
                    "name": "bob",
                    "labs_completed": 5,
                    "capstone_submitted": True,
                    "framework_demo": True,
                    "automation_demo": True,
                    "assessment_score": 90,
                },
            ]
        ),
        encoding="utf-8",
    )

    proc = subprocess.run(
        [
            sys.executable,
            str(_script_path()),
            "--attendees",
            str(attendees),
            "--fail-on-gaps",
        ],
        capture_output=True,
        text=True,
        check=False,
    )

    assert proc.returncode == 0
    payload = json.loads(proc.stdout)
    assert payload["all_certified"] is True
    assert payload["pass_rate"] == 1.0


def test_training_report_fails_closed_on_malformed_attendee_field_types(tmp_path: Path):
    attendees = tmp_path / "attendees.json"
    attendees.write_text(
        json.dumps(
            [
                {
                    "name": "alice",
                    "labs_completed": 5,
                    "capstone_submitted": "false",
                    "framework_demo": "true",
                    "automation_demo": "true",
                    "assessment_score": "95",
                }
            ]
        ),
        encoding="utf-8",
    )

    proc = subprocess.run(
        [
            sys.executable,
            str(_script_path()),
            "--attendees",
            str(attendees),
            "--fail-on-gaps",
        ],
        capture_output=True,
        text=True,
        check=False,
    )

    assert proc.returncode == 1
    payload = json.loads(proc.stdout)
    assert payload["all_certified"] is False
    assert payload["failed_attendees"] == 1
    row = payload["attendees"][0]
    assert row["passed"] is False
    assert any(
        "must be boolean" in err or "must be numeric" in err for err in row["validation_errors"]
    )


def test_training_report_rejects_non_object_attendee_rows(tmp_path: Path):
    attendees = tmp_path / "attendees.json"
    attendees.write_text(
        json.dumps(
            [
                {
                    "name": "alice",
                    "labs_completed": 5,
                    "capstone_submitted": True,
                    "framework_demo": True,
                    "automation_demo": True,
                    "assessment_score": 85,
                },
                "not-an-object",
            ]
        ),
        encoding="utf-8",
    )

    proc = subprocess.run(
        [
            sys.executable,
            str(_script_path()),
            "--attendees",
            str(attendees),
            "--fail-on-gaps",
        ],
        capture_output=True,
        text=True,
        check=False,
    )

    assert proc.returncode == 2
    assert "attendees[1] must be a JSON object" in proc.stderr


def test_training_report_fails_closed_on_non_string_attendee_identity(tmp_path: Path):
    attendees = tmp_path / "attendees.json"
    attendees.write_text(
        json.dumps(
            [
                {
                    "name": {"display": "alice"},
                    "labs_completed": 5,
                    "capstone_submitted": True,
                    "framework_demo": True,
                    "automation_demo": True,
                    "assessment_score": 90,
                }
            ]
        ),
        encoding="utf-8",
    )

    proc = subprocess.run(
        [
            sys.executable,
            str(_script_path()),
            "--attendees",
            str(attendees),
            "--fail-on-gaps",
        ],
        capture_output=True,
        text=True,
        check=False,
    )

    assert proc.returncode == 1
    payload = json.loads(proc.stdout)
    row = payload["attendees"][0]
    assert row["name"] == "attendee-1"
    assert row["passed"] is False
    assert any("name/id must be a non-empty string" in err for err in row["validation_errors"])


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
    assert "error: training certification report I/O failed: bad parser" in captured.err


def test_main_returns_1_when_attendee_evaluation_raises(monkeypatch, capsys) -> None:
    module = _load_module()

    class _Args:
        attendees = "attendees.json"
        required_labs = 5
        min_score = 80.0
        output = ""
        fail_on_gaps = False

    monkeypatch.setattr(module.argparse.ArgumentParser, "parse_args", lambda self: _Args())
    monkeypatch.setattr(module, "_validate_cli_configuration", lambda _args: [])
    monkeypatch.setattr(module, "_load_attendees", lambda _path: [{"name": "alice"}])
    monkeypatch.setattr(
        module,
        "_evaluate_attendee",
        lambda *_args, **_kwargs: (_ for _ in ()).throw(RuntimeError("boom")),
    )

    result_code = module.main()
    captured = capsys.readouterr()

    assert result_code == 1
    assert "error: training certification report failed: boom" in captured.err


def test_training_report_writes_valid_json_to_output_file(tmp_path: Path) -> None:
    attendees = tmp_path / "attendees.json"
    output_path = tmp_path / "report.json"
    attendees.write_text(
        json.dumps(
            [
                {
                    "name": "alice",
                    "labs_completed": 5,
                    "capstone_submitted": True,
                    "framework_demo": True,
                    "automation_demo": True,
                    "assessment_score": 85,
                },
            ]
        ),
        encoding="utf-8",
    )

    proc = subprocess.run(
        [
            sys.executable,
            str(_script_path()),
            "--attendees",
            str(attendees),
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
    assert "all_certified" in written
