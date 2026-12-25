from __future__ import annotations

import importlib.util
import builtins
import json
import sys
import types
from pathlib import Path


def _load_module():
    repo_root = Path(__file__).resolve().parent.parent
    script_path = repo_root / "scripts" / "validate_dask_integration.py"
    spec = importlib.util.spec_from_file_location("validate_dask_integration", script_path)
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def test_validate_cli_configuration_rejects_non_boolean_flags() -> None:
    module = _load_module()

    class _Args:
        json = "true"  # type: ignore[assignment]
        require_hooks = 1  # type: ignore[assignment]
        check_guard_api = "false"  # type: ignore[assignment]
        check_scheduler_api = 0  # type: ignore[assignment]
        stage = "dask-compute"
        run_id = ""

    errors = module._validate_cli_configuration(_Args())
    assert any("--json flag must be boolean" in row for row in errors)
    assert any("--require-hooks flag must be boolean" in row for row in errors)
    assert any("--check-guard-api flag must be boolean" in row for row in errors)
    assert any("--check-scheduler-api flag must be boolean" in row for row in errors)


def test_validate_cli_configuration_rejects_non_string_or_empty_stage() -> None:
    module = _load_module()

    class _Args:
        json = False
        require_hooks = False
        check_guard_api = False
        check_scheduler_api = False
        stage = 123  # type: ignore[assignment]
        run_id = ""

    errors = module._validate_cli_configuration(_Args())
    assert any("--stage must be a non-empty string" in row for row in errors)


def test_validate_cli_configuration_rejects_non_string_run_id() -> None:
    module = _load_module()

    class _Args:
        json = False
        require_hooks = False
        check_guard_api = False
        check_scheduler_api = False
        stage = "dask-compute"
        run_id = 123  # type: ignore[assignment]

    errors = module._validate_cli_configuration(_Args())
    assert any("--run-id must be a string" in row for row in errors)


def test_validate_cli_configuration_accepts_valid_inputs() -> None:
    module = _load_module()

    class _Args:
        json = True
        require_hooks = True
        check_guard_api = True
        check_scheduler_api = True
        stage = "dask-compute"
        run_id = "ci-123"

    assert module._validate_cli_configuration(_Args()) == []


def test_strict_bool_field_rejects_non_boolean_values() -> None:
    module = _load_module()
    value, ok = module._strict_bool_field({"available": "true"}, "available")
    assert value is False
    assert ok is False


def test_strict_bool_field_accepts_boolean_values() -> None:
    module = _load_module()
    value, ok = module._strict_bool_field({"available": True}, "available")
    assert value is True
    assert ok is True


def test_extract_signature_artifact_sha256_rejects_non_string() -> None:
    module = _load_module()
    value, ok = module._extract_signature_artifact_sha256({"artifact_sha256": 123})
    assert value == ""
    assert ok is False


def test_extract_signature_artifact_sha256_accepts_string() -> None:
    module = _load_module()
    value, ok = module._extract_signature_artifact_sha256({"artifact_sha256": "abc"})
    assert value == "abc"
    assert ok is True


def test_main_rejects_non_boolean_flags_even_if_prevalidation_is_bypassed(
    monkeypatch, capsys
) -> None:
    module = _load_module()

    class _Args:
        json = "true"  # type: ignore[assignment]
        require_hooks = False
        check_guard_api = False
        check_scheduler_api = False
        stage = "dask-compute"
        run_id = ""

    monkeypatch.setattr(
        module,
        "_build_parser",
        lambda: type("_P", (), {"parse_args": lambda self: _Args()})(),
    )
    monkeypatch.setattr(module, "_validate_cli_configuration", lambda _args: [])

    result_code = module.main()
    captured = capsys.readouterr()
    assert result_code == 2
    assert "--json flag must be boolean" in captured.err


def test_main_check_scheduler_api_succeeds_without_dask_install(monkeypatch, capsys) -> None:
    module = _load_module()

    monkeypatch.setattr(
        module.sys,
        "argv",
        ["validate_dask_integration.py", "--json", "--check-scheduler-api"],
    )

    assert module.main() == 0
    payload = __import__("json").loads(capsys.readouterr().out)
    scheduler_check = payload.get("scheduler_callback_api", {})
    assert scheduler_check.get("available") is True
    assert scheduler_check.get("telemetry_counters_present") is True


def test_main_returns_structured_error_when_runtime_guard_constructor_raises(
    monkeypatch, capsys
) -> None:
    module = _load_module()

    class _Args:
        json = True
        require_hooks = False
        check_guard_api = False
        check_scheduler_api = False
        stage = "dask-compute"
        run_id = ""

    fake_runtime_guard = types.ModuleType("runtime_guard")

    class _BrokenGuard:
        def __init__(self, *args, **kwargs) -> None:
            raise RuntimeError("broken RuntimeGuard")

    fake_runtime_guard.RuntimeGuard = _BrokenGuard  # type: ignore[attr-defined]
    fake_runtime_guard.__version__ = "test"
    fake_runtime_guard.attach_dask_guard = lambda *a, **k: lambda: None  # type: ignore[attr-defined]
    fake_runtime_guard.collect_dask_integration_evidence = lambda *a, **k: {}  # type: ignore[attr-defined]
    fake_runtime_guard.validate_dask_integration = lambda *a, **k: {}  # type: ignore[attr-defined]

    monkeypatch.setitem(sys.modules, "runtime_guard", fake_runtime_guard)
    monkeypatch.setattr(
        module,
        "_build_parser",
        lambda: type("_P", (), {"parse_args": lambda self: _Args()})(),
    )
    monkeypatch.setattr(module, "_validate_cli_configuration", lambda _args: [])

    result_code = module.main()
    payload = json.loads(capsys.readouterr().out)
    assert result_code == 1
    assert any("runtime guard validation failed" in row for row in payload.get("errors", []))


def test_main_returns_structured_error_when_output_write_fails(monkeypatch, capsys) -> None:
    module = _load_module()

    class _Args:
        json = True
        require_hooks = False
        check_guard_api = False
        check_scheduler_api = False
        stage = "dask-compute"
        run_id = ""

    fake_runtime_guard = types.ModuleType("runtime_guard")
    fake_runtime_guard.RuntimeGuard = type("_Guard", (), {})  # type: ignore[attr-defined]
    fake_runtime_guard.__version__ = "test"
    fake_runtime_guard.attach_dask_guard = lambda *a, **k: lambda: None  # type: ignore[attr-defined]
    fake_runtime_guard.collect_dask_integration_evidence = lambda *a, **k: {}  # type: ignore[attr-defined]
    fake_runtime_guard.validate_dask_integration = lambda *a, **k: {}  # type: ignore[attr-defined]

    monkeypatch.setitem(sys.modules, "runtime_guard", fake_runtime_guard)
    monkeypatch.setattr(
        module,
        "_build_parser",
        lambda: type("_P", (), {"parse_args": lambda self: _Args()})(),
    )
    monkeypatch.setattr(module, "_validate_cli_configuration", lambda _args: [])
    monkeypatch.setattr(
        module.Path, "resolve", lambda self: (_ for _ in ()).throw(OSError("bad path"))
    )

    result_code = module.main()
    captured = capsys.readouterr()

    assert result_code == 2
    assert "error: dask integration report I/O failed: bad path" in captured.err


def test_main_returns_2_when_parser_setup_raises_oserror(monkeypatch, capsys) -> None:
    module = _load_module()
    monkeypatch.setattr(
        module,
        "_build_parser",
        lambda: (_ for _ in ()).throw(OSError("bad parser")),
    )

    result_code = module.main()
    captured = capsys.readouterr()

    assert result_code == 2
    assert "error: dask integration report I/O failed: bad parser" in captured.err


def test_main_returns_1_when_runtime_guard_import_unavailable(monkeypatch, capsys) -> None:
    module = _load_module()

    class _Args:
        json = True
        require_hooks = False
        check_guard_api = False
        check_scheduler_api = False
        stage = "dask-compute"
        run_id = ""

    real_import = builtins.__import__

    def _import(name, globals=None, locals=None, fromlist=(), level=0):
        if name == "runtime_guard":
            raise ImportError("missing runtime_guard")
        return real_import(name, globals, locals, fromlist, level)

    monkeypatch.setattr(builtins, "__import__", _import)
    monkeypatch.setattr(
        module,
        "_build_parser",
        lambda: type("_P", (), {"parse_args": lambda self: _Args()})(),
    )
    monkeypatch.setattr(module, "_validate_cli_configuration", lambda _args: [])

    result_code = module.main()
    payload = json.loads(capsys.readouterr().out)

    assert result_code == 1
    assert payload.get("api_importable") is False
    assert any(
        "runtime_guard import failed: missing runtime_guard" in row
        for row in payload.get("errors", [])
    )


def test_main_returns_1_with_stderr_when_runtime_guard_import_unavailable(
    monkeypatch, capsys
) -> None:
    module = _load_module()

    class _Args:
        json = False
        require_hooks = False
        check_guard_api = False
        check_scheduler_api = False
        stage = "dask-compute"
        run_id = ""

    real_import = builtins.__import__

    def _import(name, globals=None, locals=None, fromlist=(), level=0):
        if name == "runtime_guard":
            raise ImportError("missing runtime_guard")
        return real_import(name, globals, locals, fromlist, level)

    monkeypatch.setattr(builtins, "__import__", _import)
    monkeypatch.setattr(
        module,
        "_build_parser",
        lambda: type("_P", (), {"parse_args": lambda self: _Args()})(),
    )
    monkeypatch.setattr(module, "_validate_cli_configuration", lambda _args: [])

    result_code = module.main()
    captured = capsys.readouterr()

    assert result_code == 1
    assert "[FAIL] runtime_guard not importable: missing runtime_guard" in captured.err


def test_main_returns_1_when_validation_raises_unexpected_exception(monkeypatch, capsys) -> None:
    module = _load_module()
    monkeypatch.setattr(
        module,
        "_build_parser",
        lambda: (_ for _ in ()).throw(RuntimeError("boom")),
    )
    result_code = module.main()
    captured = capsys.readouterr()
    assert result_code == 1
    assert "dask integration validation failed: boom" in captured.err
