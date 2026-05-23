from __future__ import annotations

import importlib.util
import json
import subprocess
import sys
from pathlib import Path


def _script_path() -> Path:
    return Path(__file__).resolve().parents[1] / "scripts" / "soc2_readiness_report.py"


def _load_module():
    script_path = _script_path()
    spec = importlib.util.spec_from_file_location("soc2_readiness_report", script_path)
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def test_soc2_cli_fail_on_gaps_exits_1(tmp_path: Path):
    controls = tmp_path / "controls.json"
    evidence = tmp_path / "evidence.json"

    controls.write_text(
        json.dumps({"CC6.1": True, "CC7.1": False, "CC8.1": True}),
        encoding="utf-8",
    )
    evidence.write_text(
        json.dumps({"CC6.1": ["access-review-log"], "CC8.1": ["change-approval-record"]}),
        encoding="utf-8",
    )

    proc = subprocess.run(
        [
            sys.executable,
            str(_script_path()),
            "--controls",
            str(controls),
            "--evidence",
            str(evidence),
            "--fail-on-gaps",
        ],
        capture_output=True,
        text=True,
        check=False,
    )

    assert proc.returncode == 1
    payload = json.loads(proc.stdout)
    assert payload["status"] in {"gaps-found", "evidence-missing"}


def test_soc2_cli_ready_with_required_controls_scope_exits_0(tmp_path: Path):
    controls = tmp_path / "controls.json"
    evidence = tmp_path / "evidence.json"
    required = tmp_path / "required_controls.json"

    controls.write_text(
        json.dumps({"CC6.1": True}),
        encoding="utf-8",
    )
    evidence.write_text(
        json.dumps({"CC6.1": ["access-review-log", "privileged-action-audit-trail"]}),
        encoding="utf-8",
    )
    required.write_text(
        json.dumps({"CC6.1": "Logical access controls and role-bound privileged actions."}),
        encoding="utf-8",
    )

    proc = subprocess.run(
        [
            sys.executable,
            str(_script_path()),
            "--controls",
            str(controls),
            "--evidence",
            str(evidence),
            "--required-controls",
            str(required),
            "--fail-on-gaps",
        ],
        capture_output=True,
        text=True,
        check=False,
    )

    assert proc.returncode == 0
    payload = json.loads(proc.stdout)
    assert payload["status"] == "ready"
    assert payload["missing_required_controls"] == []


def test_soc2_cli_writes_valid_json_to_output_file(tmp_path: Path):
    import json as _json

    controls = tmp_path / "controls.json"
    evidence = tmp_path / "evidence.json"
    output_path = tmp_path / "readiness.json"

    controls.write_text(_json.dumps({"CC6.1": True}), encoding="utf-8")
    evidence.write_text(
        _json.dumps({"CC6.1": ["access-review-log"]}), encoding="utf-8"
    )

    proc = subprocess.run(
        [
            sys.executable,
            str(_script_path()),
            "--controls",
            str(controls),
            "--evidence",
            str(evidence),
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
    written = _json.loads(output_path.read_text(encoding="utf-8"))
    assert "status" in written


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
    assert "error: soc2 readiness report I/O failed: bad parser" in captured.err


def test_main_returns_1_when_readiness_builder_raises(monkeypatch, capsys) -> None:
    module = _load_module()

    class _Args:
        controls = "controls.json"
        required_controls = None
        evidence = "evidence.json"
        output = ""
        fail_on_gaps = False

    monkeypatch.setattr(module.argparse.ArgumentParser, "parse_args", lambda self: _Args())
    monkeypatch.setattr(module, "_validate_cli_configuration", lambda _args: [])
    monkeypatch.setattr(module, "_load_json", lambda _path, expected=None: {})
    monkeypatch.setattr(
        module,
        "soc2_readiness_report",
        lambda *_args, **_kwargs: (_ for _ in ()).throw(RuntimeError("boom")),
    )

    result_code = module.main()
    captured = capsys.readouterr()

    assert result_code == 1
    assert "error: soc2 readiness report failed: boom" in captured.err
