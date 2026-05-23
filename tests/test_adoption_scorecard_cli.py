from __future__ import annotations

import importlib.util
import json
import subprocess
import sys
from pathlib import Path


def _script_path() -> Path:
    return Path(__file__).resolve().parents[1] / "scripts" / "adoption_scorecard.py"


def _load_module():
    script_path = _script_path()
    spec = importlib.util.spec_from_file_location("adoption_scorecard", script_path)
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def test_cli_warns_and_coerces_non_strict(tmp_path: Path):
    input_path = tmp_path / "records.json"
    input_path.write_text(
        json.dumps(
            [
                {"stage": "production", "evidence": "bad-type"},
                {"team": "alpha", "stage": "pilot", "evidence": ["ok"]},
            ]
        ),
        encoding="utf-8",
    )

    proc = subprocess.run(
        [sys.executable, str(_script_path()), "--input", str(input_path)],
        capture_output=True,
        text=True,
        check=False,
    )

    assert proc.returncode == 0
    assert "warning:" in proc.stderr
    payload = json.loads(proc.stdout)
    assert payload["input_records"] == 2
    assert len(payload["validation_warnings"]) >= 1


def test_cli_fails_in_strict_mode_on_missing_team(tmp_path: Path):
    input_path = tmp_path / "records.json"
    input_path.write_text(
        json.dumps(
            [
                {"stage": "production", "evidence": ["ok"]},
            ]
        ),
        encoding="utf-8",
    )

    proc = subprocess.run(
        [sys.executable, str(_script_path()), "--input", str(input_path), "--strict"],
        capture_output=True,
        text=True,
        check=False,
    )

    assert proc.returncode == 2
    assert "missing team/name" in proc.stderr


def test_cli_warns_and_sets_unknown_stage_for_non_string_stage(tmp_path: Path):
    input_path = tmp_path / "records.json"
    input_path.write_text(
        json.dumps(
            [
                {"team": "alpha", "stage": 123, "evidence": ["ok"]},
            ]
        ),
        encoding="utf-8",
    )

    proc = subprocess.run(
        [sys.executable, str(_script_path()), "--input", str(input_path)],
        capture_output=True,
        text=True,
        check=False,
    )

    assert proc.returncode == 0
    assert "stage must be a string" in proc.stderr
    payload = json.loads(proc.stdout)
    assert payload["stage_counts"]["unknown"] == 1


def test_cli_writes_valid_json_to_output_file(tmp_path: Path) -> None:
    input_path = tmp_path / "records.json"
    output_path = tmp_path / "scorecard.json"
    input_path.write_text(
        json.dumps(
            [{"team": "alpha", "stage": "production", "evidence": ["access-review-log"]}]
        ),
        encoding="utf-8",
    )

    proc = subprocess.run(
        [
            sys.executable,
            str(_script_path()),
            "--input",
            str(input_path),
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
    assert written["input_records"] == 1
    assert isinstance(written["validation_warnings"], list)


def test_cli_rejects_non_object_input_rows(tmp_path: Path):
    input_path = tmp_path / "records.json"
    input_path.write_text(
        json.dumps(
            [
                {"team": "alpha", "stage": "pilot", "evidence": ["ok"]},
                "not-an-object",
            ]
        ),
        encoding="utf-8",
    )

    proc = subprocess.run(
        [sys.executable, str(_script_path()), "--input", str(input_path)],
        capture_output=True,
        text=True,
        check=False,
    )

    assert proc.returncode == 2
    assert "records[1] must be a JSON object" in proc.stderr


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
    assert "error: adoption scorecard I/O failed: bad parser" in captured.err


def test_main_returns_1_when_scorecard_builder_raises(monkeypatch, capsys) -> None:
    module = _load_module()

    class _Args:
        input = "records.json"
        output = ""
        strict = False
        success_stage = "production"

    monkeypatch.setattr(
        module.argparse.ArgumentParser,
        "parse_args",
        lambda self: _Args(),
    )
    monkeypatch.setattr(module, "_load_records", lambda _path: [])
    monkeypatch.setattr(module, "_normalize_records", lambda rows, strict=False: (rows, []))
    monkeypatch.setattr(
        module,
        "build_adoption_scorecard",
        lambda *_args, **_kwargs: (_ for _ in ()).throw(RuntimeError("boom")),
    )

    result_code = module.main()
    captured = capsys.readouterr()

    assert result_code == 1
    assert "error: adoption scorecard failed: boom" in captured.err
