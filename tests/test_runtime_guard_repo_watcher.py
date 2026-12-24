from __future__ import annotations

import importlib.util
import sys
from pathlib import Path


def _load_module():
    repo_root = Path(__file__).resolve().parent.parent
    script_path = repo_root / "scripts" / "runtime_guard_repo_watcher.py"
    spec = importlib.util.spec_from_file_location("runtime_guard_repo_watcher", script_path)
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def test_validate_cli_configuration_rejects_non_string_paths_and_stage() -> None:
    module = _load_module()

    class _Args:
        repo_path = 101  # type: ignore[assignment]
        stage = None  # type: ignore[assignment]
        interval_active = 15.0
        interval_idle = 60.0
        cooldown_s = 30.0
        log_tag = ""
        once = False

    errors = module._validate_cli_configuration(_Args())
    assert any("--repo-path must be a non-empty string" in row for row in errors)
    assert any("--stage must be a non-empty string" in row for row in errors)


def test_validate_cli_configuration_rejects_non_numeric_intervals() -> None:
    module = _load_module()

    class _Args:
        repo_path = "/tmp/repo"
        stage = "repo-background"
        interval_active = "15"  # type: ignore[assignment]
        interval_idle = -1
        cooldown_s = True  # type: ignore[assignment]
        log_tag = ""
        once = False

    errors = module._validate_cli_configuration(_Args())
    assert any("--interval-active must be a non-negative number" in row for row in errors)
    assert any("--interval-idle must be a non-negative number" in row for row in errors)
    assert any("--cooldown-s must be a non-negative number" in row for row in errors)


def test_validate_cli_configuration_rejects_non_string_log_tag_and_once_flag() -> None:
    module = _load_module()

    class _Args:
        repo_path = "/tmp/repo"
        stage = "repo-background"
        interval_active = 15.0
        interval_idle = 60.0
        cooldown_s = 30.0
        log_tag = 123  # type: ignore[assignment]
        once = "true"  # type: ignore[assignment]

    errors = module._validate_cli_configuration(_Args())
    assert any("--log-tag must be a string" in row for row in errors)
    assert any("--once flag must be boolean" in row for row in errors)


def test_validate_cli_configuration_accepts_valid_values() -> None:
    module = _load_module()

    class _Args:
        repo_path = "/tmp/repo"
        stage = "repo-background"
        interval_active = 15.0
        interval_idle = 60.0
        cooldown_s = 30.0
        log_tag = "repo"
        once = True

    assert module._validate_cli_configuration(_Args()) == []


def test_main_once_active_ignores_raising_check_and_log(monkeypatch) -> None:
    module = _load_module()

    class _Args:
        repo_path = "/tmp/repo"
        stage = "repo-background"
        interval_active = 15.0
        interval_idle = 60.0
        cooldown_s = 30.0
        log_tag = ""
        once = True

    class _GuardRaises:
        def __init__(self) -> None:
            self.calls: list[str] = []

        def check_and_log(self, stage: str = "") -> None:
            self.calls.append(stage)
            raise RuntimeError("broken check_and_log")

    guard = _GuardRaises()

    monkeypatch.setattr(module, "_STOP", False)
    monkeypatch.setattr(module, "_parse_args", lambda: _Args())
    monkeypatch.setattr(module, "_validate_cli_configuration", lambda _args: [])
    monkeypatch.setattr(module.os.path, "isdir", lambda _path: True)
    monkeypatch.setattr(module, "_is_linux_proc_available", lambda: True)
    monkeypatch.setattr(module.signal, "signal", lambda *_args, **_kwargs: None)
    monkeypatch.setattr(module, "repo_has_activity", lambda _repo: True)
    monkeypatch.setattr(module, "RuntimeGuard", lambda **_kwargs: guard)

    assert module.main() == 0
    assert guard.calls == ["repo-background"]


def test_main_returns_1_when_runtime_guard_constructor_raises(monkeypatch, capsys) -> None:
    module = _load_module()

    class _Args:
        repo_path = "/tmp/repo"
        stage = "repo-background"
        interval_active = 15.0
        interval_idle = 60.0
        cooldown_s = 30.0
        log_tag = ""
        once = True

    monkeypatch.setattr(module, "_STOP", False)
    monkeypatch.setattr(module, "_parse_args", lambda: _Args())
    monkeypatch.setattr(module, "_validate_cli_configuration", lambda _args: [])
    monkeypatch.setattr(module.os.path, "isdir", lambda _path: True)
    monkeypatch.setattr(module, "_is_linux_proc_available", lambda: True)
    monkeypatch.setattr(module.signal, "signal", lambda *_args, **_kwargs: None)
    monkeypatch.setattr(
        module,
        "RuntimeGuard",
        lambda **_kwargs: (_ for _ in ()).throw(RuntimeError("guard ctor boom")),
    )

    assert module.main() == 1
    assert "error: watcher failed: guard ctor boom" in capsys.readouterr().err


def test_main_returns_1_when_activity_scan_raises(monkeypatch, capsys) -> None:
    module = _load_module()

    class _Args:
        repo_path = "/tmp/repo"
        stage = "repo-background"
        interval_active = 15.0
        interval_idle = 60.0
        cooldown_s = 30.0
        log_tag = ""
        once = False

    class _Guard:
        def check_and_log(self, stage: str = "") -> None:
            return None

    monkeypatch.setattr(module, "_STOP", False)
    monkeypatch.setattr(module, "_parse_args", lambda: _Args())
    monkeypatch.setattr(module, "_validate_cli_configuration", lambda _args: [])
    monkeypatch.setattr(module.os.path, "isdir", lambda _path: True)
    monkeypatch.setattr(module, "_is_linux_proc_available", lambda: True)
    monkeypatch.setattr(module.signal, "signal", lambda *_args, **_kwargs: None)
    monkeypatch.setattr(module, "RuntimeGuard", lambda **_kwargs: _Guard())
    monkeypatch.setattr(
        module,
        "repo_has_activity",
        lambda _repo: (_ for _ in ()).throw(RuntimeError("scan boom")),
    )

    assert module.main() == 1
    assert "error: watcher failed: scan boom" in capsys.readouterr().err


def test_main_returns_2_when_repo_path_resolution_fails(monkeypatch, capsys) -> None:
    module = _load_module()

    class _Args:
        repo_path = "/tmp/repo"
        stage = "repo-background"
        interval_active = 15.0
        interval_idle = 60.0
        cooldown_s = 30.0
        log_tag = ""
        once = True

    monkeypatch.setattr(module, "_STOP", False)
    monkeypatch.setattr(module, "_parse_args", lambda: _Args())
    monkeypatch.setattr(module, "_validate_cli_configuration", lambda _args: [])
    monkeypatch.setattr(
        module.Path, "resolve", lambda self: (_ for _ in ()).throw(OSError("bad path"))
    )

    assert module.main() == 2
    assert "error: watcher I/O failed: bad path" in capsys.readouterr().err


def test_main_returns_1_when_runtime_guard_import_unavailable(monkeypatch, capsys) -> None:
    module = _load_module()

    class _Args:
        repo_path = "/tmp/repo"
        stage = "repo-background"
        interval_active = 15.0
        interval_idle = 60.0
        cooldown_s = 30.0
        log_tag = ""
        once = True

    monkeypatch.setattr(module, "_STOP", False)
    monkeypatch.setattr(module, "_parse_args", lambda: _Args())
    monkeypatch.setattr(module, "_validate_cli_configuration", lambda _args: [])
    monkeypatch.setattr(module.os.path, "isdir", lambda _path: True)
    monkeypatch.setattr(module, "_is_linux_proc_available", lambda: True)
    monkeypatch.setattr(module.signal, "signal", lambda *_args, **_kwargs: None)
    monkeypatch.setattr(module, "RuntimeGuard", None)
    monkeypatch.setattr(module, "_RUNTIME_GUARD_IMPORT_ERROR", "missing dependency")

    assert module.main() == 1
    assert (
        "error: watcher failed: runtime_guard import failed: missing dependency"
        in capsys.readouterr().err
    )


def test_main_returns_2_when_parser_setup_raises_oserror(monkeypatch, capsys) -> None:
    module = _load_module()
    monkeypatch.setattr(
        module.argparse.ArgumentParser,
        "parse_args",
        lambda self: (_ for _ in ()).throw(OSError("bad parser")),
    )

    assert module.main() == 2
    assert "error: watcher I/O failed: bad parser" in capsys.readouterr().err
