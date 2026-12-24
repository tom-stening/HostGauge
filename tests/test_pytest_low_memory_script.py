from __future__ import annotations

import importlib.util
import json
from pathlib import Path


def _load_module():
    repo_root = Path(__file__).resolve().parent.parent
    script_path = repo_root / "scripts" / "pytest_low_memory.py"
    spec = importlib.util.spec_from_file_location("pytest_low_memory", script_path)
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_chunking_is_deterministic() -> None:
    module = _load_module()
    items = [Path(f"tests/test_{idx}.py") for idx in range(7)]
    chunks = module._chunk(items, 3)
    assert len(chunks) == 3
    assert len(chunks[0]) == 3
    assert len(chunks[1]) == 3
    assert len(chunks[2]) == 1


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
    assert "error: low-memory pytest I/O failed: bad parser" in captured.err


def test_main_returns_2_when_tests_root_missing(monkeypatch, capsys) -> None:
    module = _load_module()

    class _Args:
        tests_root = "missing-tests"
        pattern = "test_*.py"
        batch_size = 2
        max_batches = 0
        dry_run = False
        json = True
        resume = False
        state_file = ".runtime_guard_pytest_low_memory_state.json"
        clear_state = False
        pytest_args: list[str] = []

    monkeypatch.setattr(
        module, "_build_parser", lambda: type("_P", (), {"parse_args": lambda self: _Args()})()
    )

    result_code = module.main()
    payload = json.loads(capsys.readouterr().out)

    assert result_code == 2
    assert payload.get("ok") is False
    assert any("tests root not found" in row for row in payload.get("errors", []))


def test_main_returns_0_in_dry_run(monkeypatch, tmp_path, capsys) -> None:
    module = _load_module()
    test_file = tmp_path / "test_sample.py"
    test_file.write_text("def test_ok():\n    assert True\n", encoding="utf-8")

    class _Args:
        tests_root = "tests"
        pattern = "test_*.py"
        batch_size = 2
        max_batches = 0
        dry_run = True
        json = True
        resume = False
        state_file = ".runtime_guard_pytest_low_memory_state.json"
        clear_state = False
        pytest_args: list[str] = []

    repo_root = Path(__file__).resolve().parent.parent
    monkeypatch.setattr(
        module, "_build_parser", lambda: type("_P", (), {"parse_args": lambda self: _Args()})()
    )
    monkeypatch.setattr(
        module.Path, "resolve", lambda self: repo_root / "scripts" / "pytest_low_memory.py"
    )
    monkeypatch.setattr(module, "_discover_test_files", lambda *_args, **_kwargs: [test_file])

    result_code = module.main()
    payload = json.loads(capsys.readouterr().out)

    assert result_code == 0
    assert payload.get("ok") is True
    assert payload.get("dry_run") is True
    assert payload.get("batches_total") == 1


def test_main_returns_1_when_a_batch_fails(monkeypatch, tmp_path, capsys) -> None:
    module = _load_module()
    t1 = tmp_path / "test_a.py"
    t2 = tmp_path / "test_b.py"
    t1.write_text("", encoding="utf-8")
    t2.write_text("", encoding="utf-8")

    class _Args:
        tests_root = "tests"
        pattern = "test_*.py"
        batch_size = 1
        max_batches = 0
        dry_run = False
        json = True
        resume = False
        state_file = ".runtime_guard_pytest_low_memory_state.json"
        clear_state = False
        pytest_args: list[str] = ["--", "-q"]

    repo_root = Path(__file__).resolve().parent.parent
    monkeypatch.setattr(
        module, "_build_parser", lambda: type("_P", (), {"parse_args": lambda self: _Args()})()
    )
    monkeypatch.setattr(
        module.Path, "resolve", lambda self: repo_root / "scripts" / "pytest_low_memory.py"
    )
    monkeypatch.setattr(module, "_discover_test_files", lambda *_args, **_kwargs: [t1, t2])

    calls = {"count": 0}

    def _fake_run_batch(_repo_root, _files, _args):
        calls["count"] += 1
        return 1 if calls["count"] == 2 else 0

    monkeypatch.setattr(module, "_run_batch", _fake_run_batch)

    result_code = module.main()
    payload = json.loads(capsys.readouterr().out)

    assert result_code == 1
    assert payload.get("ok") is False
    assert payload.get("batches_executed") == 2
    assert any("failed with exit code" in row for row in payload.get("errors", []))


def test_main_resume_starts_after_completed_batches(monkeypatch, tmp_path, capsys) -> None:
    module = _load_module()
    t1 = tmp_path / "test_a.py"
    t2 = tmp_path / "test_b.py"
    t1.write_text("", encoding="utf-8")
    t2.write_text("", encoding="utf-8")

    class _Args:
        tests_root = "tests"
        pattern = "test_*.py"
        batch_size = 1
        max_batches = 0
        dry_run = False
        json = True
        resume = True
        state_file = ".pytest-low-mem-state.json"
        clear_state = False
        pytest_args: list[str] = ["--", "-q"]

    repo_root = Path(__file__).resolve().parent.parent
    monkeypatch.setattr(
        module, "_build_parser", lambda: type("_P", (), {"parse_args": lambda self: _Args()})()
    )
    monkeypatch.setattr(
        module.Path, "resolve", lambda self: repo_root / "scripts" / "pytest_low_memory.py"
    )
    monkeypatch.setattr(module, "_discover_test_files", lambda *_args, **_kwargs: [t1, t2])

    pytest_args = module._sanitize_pytest_args(list(_Args.pytest_args))
    signature = module._plan_signature(
        tests_root=_Args.tests_root,
        pattern=_Args.pattern,
        batch_size=_Args.batch_size,
        max_batches=_Args.max_batches,
        files=[t1, t2],
        pytest_args=pytest_args,
    )
    state_path = repo_root / _Args.state_file
    state_path.write_text(
        json.dumps({"completed_batches": 1, "plan_signature": signature}),
        encoding="utf-8",
    )

    calls = {"count": 0}

    def _fake_run_batch(_repo_root, _files, _args):
        calls["count"] += 1
        return 0

    monkeypatch.setattr(module, "_run_batch", _fake_run_batch)

    result_code = module.main()
    payload = json.loads(capsys.readouterr().out)

    assert result_code == 0
    assert payload.get("ok") is True
    assert payload.get("resume_start_batch") == 2
    assert payload.get("state_status") == "resumed"
    assert calls["count"] == 1
    assert not state_path.exists()


def test_main_clear_state_ignores_previous_progress(monkeypatch, tmp_path, capsys) -> None:
    module = _load_module()
    t1 = tmp_path / "test_a.py"
    t2 = tmp_path / "test_b.py"
    t1.write_text("", encoding="utf-8")
    t2.write_text("", encoding="utf-8")

    class _Args:
        tests_root = "tests"
        pattern = "test_*.py"
        batch_size = 1
        max_batches = 0
        dry_run = False
        json = True
        resume = True
        state_file = ".pytest-low-mem-state-clear.json"
        clear_state = True
        pytest_args: list[str] = ["--", "-q"]

    repo_root = Path(__file__).resolve().parent.parent
    monkeypatch.setattr(
        module, "_build_parser", lambda: type("_P", (), {"parse_args": lambda self: _Args()})()
    )
    monkeypatch.setattr(
        module.Path, "resolve", lambda self: repo_root / "scripts" / "pytest_low_memory.py"
    )
    monkeypatch.setattr(module, "_discover_test_files", lambda *_args, **_kwargs: [t1, t2])

    state_path = repo_root / _Args.state_file
    state_path.write_text(
        json.dumps({"completed_batches": 99, "plan_signature": "stale"}),
        encoding="utf-8",
    )

    calls = {"count": 0}

    def _fake_run_batch(_repo_root, _files, _args):
        calls["count"] += 1
        return 0

    monkeypatch.setattr(module, "_run_batch", _fake_run_batch)

    result_code = module.main()
    payload = json.loads(capsys.readouterr().out)

    assert result_code == 0
    assert payload.get("ok") is True
    assert payload.get("resume_start_batch") == 1
    assert payload.get("state_status") == "none"
    assert calls["count"] == 2
    assert not state_path.exists()


def test_main_returns_1_when_unexpected_exception_raised(monkeypatch, capsys) -> None:
    module = _load_module()
    monkeypatch.setattr(
        module,
        "_build_parser",
        lambda: (_ for _ in ()).throw(RuntimeError("boom")),
    )
    result_code = module.main()
    captured = capsys.readouterr()
    assert result_code == 1
    assert "low-memory pytest failed: boom" in captured.err
