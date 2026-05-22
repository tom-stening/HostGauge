from __future__ import annotations

import importlib.util
import pathlib
from types import SimpleNamespace
from unittest import mock


_SCRIPT_PATH = pathlib.Path(__file__).resolve().parents[1] / "scripts" / "wsl_preflight.py"
_SPEC = importlib.util.spec_from_file_location("wsl_preflight", _SCRIPT_PATH)
assert _SPEC is not None and _SPEC.loader is not None
wsl_preflight = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(wsl_preflight)


def test_parse_psi_memory_handles_valid_content(tmp_path):
    psi = tmp_path / "memory"
    psi.write_text(
        "some avg10=12.34 avg60=5.00 avg300=1.0 total=100\n"
        "full avg10=3.21 avg60=1.23 avg300=0.1 total=50\n",
        encoding="utf-8",
    )

    out, parse_error = wsl_preflight._parse_psi_memory(str(psi))

    assert out["some_avg10"] == 12.34
    assert out["some_avg60"] == 5.0
    assert out["full_avg10"] == 3.21
    assert out["full_avg60"] == 1.23
    assert parse_error is False


def test_parse_psi_memory_marks_parse_error_for_malformed_values(tmp_path):
    psi = tmp_path / "memory"
    psi.write_text(
        "some avg10=avg avg60=5.00 avg300=1.0 total=100\n"
        "full avg10=3.21 avg60=1.23 avg300=0.1 total=50\n",
        encoding="utf-8",
    )

    out, parse_error = wsl_preflight._parse_psi_memory(str(psi))

    assert out["some_avg10"] == 0.0
    assert out["some_avg60"] == 0.0
    assert out["full_avg10"] == 3.21
    assert out["full_avg60"] == 1.23
    assert parse_error is True


def test_classify_wsl_risk_marks_parse_corruption_as_moderate_risk():
    level, score, causes, actions = wsl_preflight._classify_wsl_risk(
        {
            "guest_mem_available_mb": 6000,
            "guest_swap_used_pct": 20,
            "psi_some_avg10": 0.5,
            "psi_full_avg10": 0.0,
            "host_vm_used_pct": 40,
            "psi_parse_error": True,
        }
    )

    assert level == "moderate"
    assert score >= 2
    assert any("cannot be trusted" in row for row in causes)
    assert actions


def test_classify_wsl_risk_marks_critical_for_combined_pressure():
    level, score, causes, actions = wsl_preflight._classify_wsl_risk(
        {
            "guest_mem_available_mb": 700,
            "guest_swap_used_pct": 95,
            "psi_some_avg10": 25.0,
            "psi_full_avg10": 12.0,
            "host_vm_used_pct": 80,
        }
    )

    assert level == "critical"
    assert score >= 5
    assert causes
    assert actions


def test_classify_wsl_risk_highlights_guest_dominant_pressure_when_host_is_healthy():
    level, score, causes, actions = wsl_preflight._classify_wsl_risk(
        {
            "guest_mem_available_mb": 957,
            "guest_swap_used_pct": 29,
            "psi_some_avg10": 7.84,
            "psi_full_avg10": 2.36,
            "host_vm_used_pct": 52,
        }
    )

    assert level == "moderate"
    assert score >= 2
    assert any("guest pressure is the dominant issue" in row for row in causes)
    assert any("idle WSL distros" in row for row in actions)


def test_classify_wsl_risk_low_when_metrics_are_healthy():
    level, score, causes, actions = wsl_preflight._classify_wsl_risk(
        {
            "guest_mem_available_mb": 6000,
            "guest_swap_used_pct": 20,
            "psi_some_avg10": 0.5,
            "psi_full_avg10": 0.0,
            "host_vm_used_pct": 40,
        }
    )

    assert level == "low"
    assert score == 0
    assert causes == []
    assert actions


def test_classify_wsl_risk_handles_non_numeric_metrics_without_crashing():
    level, score, causes, actions = wsl_preflight._classify_wsl_risk(
        {
            "guest_mem_available_mb": "bad",
            "guest_swap_used_pct": "bad",
            "psi_some_avg10": "bad",
            "psi_full_avg10": "bad",
            "host_vm_used_pct": "bad",
        }
    )

    assert level in {"moderate", "high", "critical"}
    assert score >= 1
    assert any("below 1 GiB" in row for row in causes)
    assert actions


def test_read_host_snapshot_from_wsl_handles_non_numeric_csv(monkeypatch):
    monkeypatch.setattr(
        "subprocess.check_output",
        mock.Mock(
            return_value=(
                '"TotalVisibleMemorySize","FreePhysicalMemory","TotalVirtualMemorySize","FreeVirtualMemory"\n'
                '"not-a-number","123","oops","456"\n'
            )
        ),
    )

    out = wsl_preflight._read_host_snapshot_from_wsl()
    assert out["host_mem_total_mb"] == 0
    assert out["host_mem_free_mb"] == 0
    assert out["host_vm_total_mb"] == 0
    assert out["host_vm_free_mb"] == 0
    assert out["host_vm_used_pct"] == 0


def test_validate_cli_configuration_rejects_non_boolean_flags():
    class _Args:
        label = "subprocess"
        min_mb = 500
        env_prefix = "RUNTIME_GUARD"
        stage = ""
        json = "true"  # type: ignore[assignment]
        check_memory_before_start = 1  # type: ignore[assignment]
        diagnose_crash = "false"  # type: ignore[assignment]
        fail_on_risk = "none"

    errors = wsl_preflight._validate_cli_configuration(_Args())
    assert any("--json flag must be boolean" in row for row in errors)
    assert any("--check-memory-before-start flag must be boolean" in row for row in errors)
    assert any("--diagnose-crash flag must be boolean" in row for row in errors)


def test_validate_cli_configuration_rejects_invalid_numeric_and_threshold_types():
    class _Args:
        label = "subprocess"
        min_mb = "500"  # type: ignore[assignment]
        env_prefix = "RUNTIME_GUARD"
        stage = ""
        json = False
        check_memory_before_start = False
        diagnose_crash = False
        fail_on_risk = 2  # type: ignore[assignment]

    errors = wsl_preflight._validate_cli_configuration(_Args())
    assert any("--min-mb must be a non-negative integer" in row for row in errors)
    assert any("--fail-on-risk must be one of: none, high, critical" in row for row in errors)


def test_validate_cli_configuration_rejects_empty_label_and_env_prefix():
    class _Args:
        label = "   "
        min_mb = 500
        env_prefix = ""
        stage = ""
        json = False
        check_memory_before_start = False
        diagnose_crash = False
        fail_on_risk = "none"

    errors = wsl_preflight._validate_cli_configuration(_Args())
    assert any("--label must be a non-empty string" in row for row in errors)
    assert any("--env-prefix must be a non-empty string" in row for row in errors)


def test_main_returns_error_when_memory_snapshot_raises(monkeypatch, capsys):
    args = SimpleNamespace(
        label="subprocess",
        min_mb=500,
        env_prefix="RUNTIME_GUARD",
        stage="",
        json=False,
        check_memory_before_start=False,
        diagnose_crash=False,
        fail_on_risk="none",
    )

    class _Parser:
        def parse_args(self):
            return args

    class _Guard:
        def __init__(self, env_prefix: str = "RUNTIME_GUARD") -> None:
            self.env_prefix = env_prefix

        def memory_snapshot_mb(self):
            raise RuntimeError("broken memory snapshot")

    monkeypatch.setattr(wsl_preflight, "_build_parser", lambda: _Parser())
    monkeypatch.setattr(wsl_preflight, "_validate_cli_configuration", lambda _args: [])
    monkeypatch.setattr(wsl_preflight, "_check_wslconfig_cap", lambda: (True, ""))
    monkeypatch.setattr(wsl_preflight, "RuntimeGuard", _Guard)

    rc = wsl_preflight.main()
    captured = capsys.readouterr()

    assert rc == 2
    assert "failed to read memory snapshot" in captured.err


def test_main_returns_error_when_subprocess_safe_raises(monkeypatch, capsys):
    args = SimpleNamespace(
        label="subprocess",
        min_mb=500,
        env_prefix="RUNTIME_GUARD",
        stage="",
        json=False,
        check_memory_before_start=False,
        diagnose_crash=False,
        fail_on_risk="none",
    )

    class _Parser:
        def parse_args(self):
            return args

    class _Guard:
        def __init__(self, env_prefix: str = "RUNTIME_GUARD") -> None:
            self.env_prefix = env_prefix

        def memory_snapshot_mb(self):
            return (1024, 8192, 10)

        def subprocess_safe(self, label: str, min_mb: int = 500, stage: str = ""):
            raise RuntimeError("broken subprocess_safe")

    monkeypatch.setattr(wsl_preflight, "_build_parser", lambda: _Parser())
    monkeypatch.setattr(wsl_preflight, "_validate_cli_configuration", lambda _args: [])
    monkeypatch.setattr(wsl_preflight, "_check_wslconfig_cap", lambda: (True, ""))
    monkeypatch.setattr(wsl_preflight, "RuntimeGuard", _Guard)

    rc = wsl_preflight.main()
    captured = capsys.readouterr()

    assert rc == 2
    assert "failed to evaluate subprocess safety" in captured.err


def test_main_returns_error_when_diagnose_crash_raises(monkeypatch, capsys):
    args = SimpleNamespace(
        label="subprocess",
        min_mb=500,
        env_prefix="RUNTIME_GUARD",
        stage="",
        json=False,
        check_memory_before_start=False,
        diagnose_crash=True,
        fail_on_risk="none",
    )

    class _Parser:
        def parse_args(self):
            return args

    class _Guard:
        def __init__(self, env_prefix: str = "RUNTIME_GUARD") -> None:
            self.env_prefix = env_prefix

        def memory_snapshot_mb(self):
            return (1024, 8192, 10)

    monkeypatch.setattr(wsl_preflight, "_build_parser", lambda: _Parser())
    monkeypatch.setattr(wsl_preflight, "_validate_cli_configuration", lambda _args: [])
    monkeypatch.setattr(wsl_preflight, "_check_wslconfig_cap", lambda: (True, ""))
    monkeypatch.setattr(wsl_preflight, "RuntimeGuard", _Guard)
    monkeypatch.setattr(
        wsl_preflight,
        "collect_wsl_crash_diagnostics",
        lambda: (_ for _ in ()).throw(RuntimeError("diagnose boom")),
    )

    rc = wsl_preflight.main()
    captured = capsys.readouterr()

    assert rc == 1
    assert "error: wsl preflight failed: diagnose boom" in captured.err


def test_main_returns_2_when_parser_setup_raises_oserror(monkeypatch, capsys):
    monkeypatch.setattr(
        wsl_preflight,
        "_build_parser",
        lambda: (_ for _ in ()).throw(OSError("bad parser")),
    )

    rc = wsl_preflight.main()
    captured = capsys.readouterr()

    assert rc == 2
    assert "error: wsl preflight I/O failed: bad parser" in captured.err


def test_main_returns_1_when_runtime_guard_import_unavailable(monkeypatch, capsys):
    args = SimpleNamespace(
        label="subprocess",
        min_mb=500,
        env_prefix="RUNTIME_GUARD",
        stage="",
        json=False,
        check_memory_before_start=False,
        diagnose_crash=False,
        fail_on_risk="none",
    )

    class _Parser:
        def parse_args(self):
            return args

    monkeypatch.setattr(wsl_preflight, "_build_parser", lambda: _Parser())
    monkeypatch.setattr(wsl_preflight, "_validate_cli_configuration", lambda _args: [])
    monkeypatch.setattr(wsl_preflight, "RuntimeGuard", None)
    monkeypatch.setattr(wsl_preflight, "_RUNTIME_GUARD_IMPORT_ERROR", "missing runtime_guard")

    rc = wsl_preflight.main()
    captured = capsys.readouterr()

    assert rc == 1
    assert (
        "error: wsl preflight failed: runtime_guard import failed: missing runtime_guard"
        in captured.err
    )
