from __future__ import annotations

import importlib.util
import sys
from pathlib import Path


def _load_module():
    repo_root = Path(__file__).resolve().parent.parent
    script_path = repo_root / "scripts" / "adoption_scorecard.py"
    spec = importlib.util.spec_from_file_location("adoption_scorecard", script_path)
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def test_validate_cli_configuration_rejects_non_string_paths() -> None:
    module = _load_module()

    class _Args:
        input = 101  # type: ignore[assignment]
        output = 202  # type: ignore[assignment]
        strict = False
        success_stage = "production"

    errors = module._validate_cli_configuration(_Args())
    assert any("--input must be a non-empty string path" in row for row in errors)
    assert any("--output must be a string path" in row for row in errors)


def test_validate_cli_configuration_rejects_non_boolean_strict_flag() -> None:
    module = _load_module()

    class _Args:
        input = "records.json"
        output = None
        strict = "true"  # type: ignore[assignment]
        success_stage = "production"

    errors = module._validate_cli_configuration(_Args())
    assert any("--strict flag must be boolean" in row for row in errors)


def test_validate_cli_configuration_rejects_empty_success_stage() -> None:
    module = _load_module()

    class _Args:
        input = "records.json"
        output = None
        strict = False
        success_stage = ""

    errors = module._validate_cli_configuration(_Args())
    assert any("--success-stage must be a non-empty string" in row for row in errors)


def test_validate_cli_configuration_accepts_valid_values() -> None:
    module = _load_module()

    class _Args:
        input = "records.json"
        output = "scorecard.json"
        strict = True
        success_stage = "production"

    assert module._validate_cli_configuration(_Args()) == []


def test_normalize_records_warns_on_non_string_stage_and_evidence_items() -> None:
    module = _load_module()

    records, warnings = module._normalize_records(
        [
            {
                "team": "alpha",
                "stage": 123,
                "evidence": ["ok", 9],
            }
        ],
        strict=False,
    )

    assert records[0]["team"] == "alpha"
    assert records[0]["stage"] == "unknown"
    assert records[0]["evidence"] == ["ok"]
    assert any("stage must be a string" in row for row in warnings)
    assert any("evidence items must be strings" in row for row in warnings)


def test_normalize_records_strict_rejects_non_string_team() -> None:
    module = _load_module()

    try:
        module._normalize_records(
            [{"team": 42, "stage": "pilot", "evidence": ["ok"]}],
            strict=True,
        )
    except ValueError as exc:
        assert "team/name must be a string" in str(exc)
    else:
        assert False, "Expected ValueError for non-string team"


def test_main_returns_two_when_input_file_missing(tmp_path, monkeypatch, capsys) -> None:
    module = _load_module()

    class _Args:
        input = str(tmp_path / "missing.json")
        output = None
        strict = False
        success_stage = "production"

    monkeypatch.setattr(module.argparse.ArgumentParser, "parse_args", lambda self: _Args())

    code = module.main()
    captured = capsys.readouterr()

    assert code == 2
    assert "error: adoption scorecard I/O failed:" in captured.err


def test_main_returns_one_when_scorecard_build_raises(tmp_path, monkeypatch, capsys) -> None:
    module = _load_module()
    input_path = tmp_path / "records.json"
    input_path.write_text("[]\n", encoding="utf-8")

    class _Args:
        input = str(input_path)
        output = None
        strict = False
        success_stage = "production"

    monkeypatch.setattr(module.argparse.ArgumentParser, "parse_args", lambda self: _Args())
    monkeypatch.setattr(
        module,
        "build_adoption_scorecard",
        lambda *_args, **_kwargs: (_ for _ in ()).throw(RuntimeError("scorecard boom")),
    )

    code = module.main()
    captured = capsys.readouterr()

    assert code == 1
    assert "error: adoption scorecard failed: scorecard boom" in captured.err


def test_main_returns_one_when_runtime_guard_import_unavailable(
    tmp_path, monkeypatch, capsys
) -> None:
    module = _load_module()
    input_path = tmp_path / "records.json"
    input_path.write_text("[]\n", encoding="utf-8")

    class _Args:
        input = str(input_path)
        output = None
        strict = False
        success_stage = "production"

    monkeypatch.setattr(module.argparse.ArgumentParser, "parse_args", lambda self: _Args())
    monkeypatch.setattr(module, "build_adoption_scorecard", None)
    monkeypatch.setattr(module, "_RUNTIME_GUARD_IMPORT_ERROR", "missing runtime_guard")

    code = module.main()
    captured = capsys.readouterr()

    assert code == 1
    assert (
        "error: adoption scorecard failed: runtime_guard import failed: missing runtime_guard"
        in captured.err
    )


def test_main_returns_two_when_parser_setup_raises_oserror(monkeypatch, capsys) -> None:
    module = _load_module()

    monkeypatch.setattr(
        module.argparse.ArgumentParser,
        "parse_args",
        lambda self: (_ for _ in ()).throw(OSError("bad parser")),
    )

    code = module.main()
    captured = capsys.readouterr()

    assert code == 2
    assert "error: adoption scorecard I/O failed: bad parser" in captured.err
