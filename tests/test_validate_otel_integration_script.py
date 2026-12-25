from __future__ import annotations

import importlib.util
import builtins
import json
import sys
import types
from pathlib import Path


def _load_module():
    repo_root = Path(__file__).resolve().parent.parent
    script_path = repo_root / "scripts" / "validate_otel_integration.py"
    spec = importlib.util.spec_from_file_location("validate_otel_integration", script_path)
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
        check_wrapper_markers = "false"  # type: ignore[assignment]
        run_id = ""

    errors = module._validate_cli_configuration(_Args())
    assert any("--json flag must be boolean" in row for row in errors)
    assert any("--require-hooks flag must be boolean" in row for row in errors)
    assert any("--check-wrapper-markers flag must be boolean" in row for row in errors)


def test_validate_cli_configuration_rejects_non_string_run_id() -> None:
    module = _load_module()

    class _Args:
        json = False
        require_hooks = False
        check_wrapper_markers = False
        run_id = 101  # type: ignore[assignment]

    errors = module._validate_cli_configuration(_Args())
    assert any("--run-id must be a string" in row for row in errors)


def test_validate_cli_configuration_accepts_valid_values() -> None:
    module = _load_module()

    class _Args:
        json = True
        require_hooks = True
        check_wrapper_markers = True
        run_id = "ci-otel"

    assert module._validate_cli_configuration(_Args()) == []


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


def test_main_returns_structured_error_when_runtime_guard_constructor_raises(
    monkeypatch, capsys
) -> None:
    module = _load_module()

    class _Args:
        json = True
        require_hooks = False
        check_wrapper_markers = False
        run_id = ""

    fake_runtime_guard = types.ModuleType("runtime_guard")

    class _BrokenGuard:
        def __init__(self, *args, **kwargs) -> None:
            raise RuntimeError("broken RuntimeGuard")

    fake_runtime_guard.RuntimeGuard = _BrokenGuard  # type: ignore[attr-defined]
    fake_runtime_guard.__version__ = "test"
    fake_runtime_guard.validate_otel_integration = lambda *a, **k: {}  # type: ignore[attr-defined]
    fake_runtime_guard.collect_otel_integration_evidence = lambda *a, **k: {}  # type: ignore[attr-defined]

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


def test_main_returns_structured_error_when_path_resolution_fails(monkeypatch, capsys) -> None:
    module = _load_module()

    class _Args:
        json = True
        require_hooks = False
        check_wrapper_markers = False
        run_id = ""

    fake_runtime_guard = types.ModuleType("runtime_guard")
    fake_runtime_guard.RuntimeGuard = type("_Guard", (), {})  # type: ignore[attr-defined]
    fake_runtime_guard.__version__ = "test"
    fake_runtime_guard.validate_otel_integration = lambda *a, **k: {}  # type: ignore[attr-defined]
    fake_runtime_guard.collect_otel_integration_evidence = lambda *a, **k: {}  # type: ignore[attr-defined]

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
    assert "error: otel integration report I/O failed: bad path" in captured.err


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
    assert "error: otel integration report I/O failed: bad parser" in captured.err


def test_main_returns_1_when_runtime_guard_import_unavailable(monkeypatch, capsys) -> None:
    module = _load_module()

    class _Args:
        json = True
        require_hooks = False
        check_wrapper_markers = False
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
        check_wrapper_markers = False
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
    assert "otel integration validation failed: boom" in captured.err
