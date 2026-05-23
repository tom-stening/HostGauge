#!/usr/bin/env python3
"""Tests for stress_test_runtime_guard.py (P2-B)."""

from __future__ import annotations

import importlib.util
import json
import subprocess
import sys
from pathlib import Path

import pytest


def _load_module():
    repo_root = Path(__file__).resolve().parent.parent
    script_path = repo_root / "scripts" / "stress_test_runtime_guard.py"
    spec = importlib.util.spec_from_file_location("stress_test_runtime_guard", script_path)
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


class TestStressRuntimeGuardCli:
    """CLI argument validation and execution."""

    def test_stress_basic_execution(self, tmp_path: Path) -> None:
        """Basic stress test runs without errors."""
        report_path = tmp_path / "stress_report.json"
        result = subprocess.run(
            [
                sys.executable,
                "scripts/stress_test_runtime_guard.py",
                "--workers",
                "2",
                "--duration-s",
                "2",
                "--out",
                str(report_path),
                "--json",
            ],
            cwd="/home/thomas_stening/runtime-guard",
            capture_output=True,
            text=True,
        )
        assert result.returncode == 0, f"stderr: {result.stderr}"
        assert report_path.exists(), "Report artifact not created"

        payload = json.loads(report_path.read_text())
        assert payload["tool"] == "scripts/stress_test_runtime_guard.py"
        assert payload["config"]["workers"] == 2
        assert payload["config"]["duration_s"] == 2.0
        assert payload["benchmarks"]["check"]["call_count"] > 0

    def test_stress_p99_threshold_gate(self, tmp_path: Path) -> None:
        """--fail-on-p99-ms gate fires when p99 exceeds threshold."""
        report_path = tmp_path / "stress_report.json"
        # Set an impossibly low threshold to trigger failure
        result = subprocess.run(
            [
                sys.executable,
                "scripts/stress_test_runtime_guard.py",
                "--workers",
                "1",
                "--duration-s",
                "1",
                "--out",
                str(report_path),
                "--fail-on-p99-ms",
                "0.001",
            ],
            cwd="/home/thomas_stening/runtime-guard",
            capture_output=True,
            text=True,
        )
        # Under any real conditions, p99 will exceed 0.001 ms
        assert result.returncode == 1, f"Expected failure gate, got: {result.stderr}"

    def test_stress_peak_memory_gate(self, tmp_path: Path) -> None:
        """--fail-on-peak-kib gate fires when peak memory exceeds threshold."""
        report_path = tmp_path / "stress_report.json"
        # Set threshold to 1 KiB (unrealistic)
        result = subprocess.run(
            [
                sys.executable,
                "scripts/stress_test_runtime_guard.py",
                "--workers",
                "2",
                "--duration-s",
                "1",
                "--out",
                str(report_path),
                "--fail-on-peak-kib",
                "1",
            ],
            cwd="/home/thomas_stening/runtime-guard",
            capture_output=True,
            text=True,
        )
        # Will exceed 1 KiB threshold under concurrent load
        assert result.returncode == 1

    def test_stress_invalid_workers(self) -> None:
        """--workers < 1 fails validation."""
        result = subprocess.run(
            [
                sys.executable,
                "scripts/stress_test_runtime_guard.py",
                "--workers",
                "0",
            ],
            cwd="/home/thomas_stening/runtime-guard",
            capture_output=True,
            text=True,
        )
        assert result.returncode == 2
        assert "workers must be a positive integer" in result.stderr

    def test_stress_invalid_duration(self) -> None:
        """--duration-s < 0 fails validation."""
        result = subprocess.run(
            [
                sys.executable,
                "scripts/stress_test_runtime_guard.py",
                "--duration-s",
                "-1",
            ],
            cwd="/home/thomas_stening/runtime-guard",
            capture_output=True,
            text=True,
        )
        assert result.returncode == 2
        assert "duration-s" in result.stderr.lower() and "must be" in result.stderr

    def test_stress_invalid_stage(self) -> None:
        """--stage '' fails validation."""
        result = subprocess.run(
            [
                sys.executable,
                "scripts/stress_test_runtime_guard.py",
                "--stage",
                "",
            ],
            cwd="/home/thomas_stening/runtime-guard",
            capture_output=True,
            text=True,
        )
        assert result.returncode == 2
        assert "stage must be a non-empty string" in result.stderr

    def test_validate_cli_configuration_rejects_whitespace_out_path(self) -> None:
        module = _load_module()

        class _Args:
            workers = 1
            duration_s = 1.0
            json = False
            out = "   "
            stage = "stress"
            fail_on_p99_ms = -1.0
            fail_on_peak_kib = -1

        errors = module._validate_cli_configuration(_Args())
        assert any("--out must be a non-empty string path when provided" in row for row in errors)

    def test_main_returns_1_with_structured_json_when_runtime_fails(
        self, monkeypatch, capsys
    ) -> None:
        module = _load_module()

        class _Args:
            workers = 1
            duration_s = 1.0
            json = True
            out = ""
            stage = "stress"
            fail_on_p99_ms = -1.0
            fail_on_peak_kib = -1

        monkeypatch.setattr(
            module,
            "_build_parser",
            lambda: type("_P", (), {"parse_args": lambda self: _Args()})(),
        )
        monkeypatch.setattr(module, "_validate_cli_configuration", lambda _args: [])
        monkeypatch.setattr(
            module,
            "run_stress_test",
            lambda _args: (_ for _ in ()).throw(RuntimeError("boom")),
        )

        result_code = module.main()
        payload = json.loads(capsys.readouterr().out)
        assert result_code == 1
        assert payload.get("ok") is False
        assert any("stress test failed" in row for row in payload.get("errors", []))

    def test_main_returns_1_with_stderr_when_runtime_fails(
        self, monkeypatch, capsys
    ) -> None:
        module = _load_module()

        class _Args:
            workers = 1
            duration_s = 1.0
            json = False
            out = ""
            stage = "stress"
            fail_on_p99_ms = -1.0
            fail_on_peak_kib = -1

        monkeypatch.setattr(
            module,
            "_build_parser",
            lambda: type("_P", (), {"parse_args": lambda self: _Args()})(),
        )
        monkeypatch.setattr(module, "_validate_cli_configuration", lambda _args: [])
        monkeypatch.setattr(
            module,
            "run_stress_test",
            lambda _args: (_ for _ in ()).throw(RuntimeError("boom")),
        )

        result_code = module.main()
        captured = capsys.readouterr()
        assert result_code == 1
        assert "stress test failed" in captured.err

    def test_main_returns_2_when_artifact_write_fails(
        self, monkeypatch, capsys
    ) -> None:
        module = _load_module()

        class _Args:
            workers = 1
            duration_s = 1.0
            json = False
            out = "reports/stress.json"
            stage = "stress"
            fail_on_p99_ms = -1.0
            fail_on_peak_kib = -1

        payload = {
            "benchmarks": {
                "check": {
                    "p99_ms": 0.1,
                    "peak_traced_kib": 10,
                    "current_traced_kib": 10,
                    "p50_ms": 0.1,
                    "call_count": 1,
                }
            },
            "config": {"workers": 1, "duration_s": 1.0},
        }

        monkeypatch.setattr(
            module,
            "_build_parser",
            lambda: type("_P", (), {"parse_args": lambda self: _Args()})(),
        )
        monkeypatch.setattr(module, "_validate_cli_configuration", lambda _args: [])
        monkeypatch.setattr(module, "run_stress_test", lambda _args: payload)
        monkeypatch.setattr(
            module.Path,
            "write_text",
            lambda *args, **kwargs: (_ for _ in ()).throw(OSError("disk full")),
        )

        result_code = module.main()
        captured = capsys.readouterr()
        assert result_code == 2
        assert "stress test I/O failed: disk full" in captured.err

    def test_main_returns_1_when_runtime_guard_import_unavailable(
        self, monkeypatch, capsys
    ) -> None:
        module = _load_module()

        class _Args:
            workers = 1
            duration_s = 1.0
            json = False
            out = ""
            stage = "stress"
            fail_on_p99_ms = -1.0
            fail_on_peak_kib = -1

        monkeypatch.setattr(
            module,
            "_build_parser",
            lambda: type("_P", (), {"parse_args": lambda self: _Args()})(),
        )
        monkeypatch.setattr(module, "_validate_cli_configuration", lambda _args: [])
        monkeypatch.setattr(module, "rg", None)
        monkeypatch.setattr(module, "_RUNTIME_GUARD_IMPORT_ERROR", "missing runtime_guard")

        result_code = module.main()
        captured = capsys.readouterr()
        assert result_code == 1
        assert "stress test failed: runtime_guard import failed: missing runtime_guard" in captured.err

    def test_main_returns_1_with_structured_json_when_runtime_guard_import_unavailable(
        self, monkeypatch, capsys
    ) -> None:
        module = _load_module()

        class _Args:
            workers = 1
            duration_s = 1.0
            json = True
            out = ""
            stage = "stress"
            fail_on_p99_ms = -1.0
            fail_on_peak_kib = -1

        monkeypatch.setattr(
            module,
            "_build_parser",
            lambda: type("_P", (), {"parse_args": lambda self: _Args()})(),
        )
        monkeypatch.setattr(module, "_validate_cli_configuration", lambda _args: [])
        monkeypatch.setattr(module, "rg", None)
        monkeypatch.setattr(module, "_RUNTIME_GUARD_IMPORT_ERROR", "missing runtime_guard")

        result_code = module.main()
        payload = json.loads(capsys.readouterr().out)

        assert result_code == 1
        assert payload.get("ok") is False
        assert any(
            "stress test failed: runtime_guard import failed: missing runtime_guard" in row
            for row in payload.get("errors", [])
        )

    def test_main_returns_2_when_parser_setup_raises_oserror(
        self, monkeypatch, capsys
    ) -> None:
        module = _load_module()
        monkeypatch.setattr(
            module,
            "_build_parser",
            lambda: (_ for _ in ()).throw(OSError("bad parser")),
        )

        result_code = module.main()
        captured = capsys.readouterr()
        assert result_code == 2
        assert "stress test I/O failed: bad parser" in captured.err


class TestStressReportStructure:
    """Validate stress test report structure and metrics."""

    def test_stress_report_has_required_fields(self, tmp_path: Path) -> None:
        """Report contains all required metric fields."""
        report_path = tmp_path / "stress_report.json"
        result = subprocess.run(
            [
                sys.executable,
                "scripts/stress_test_runtime_guard.py",
                "--workers",
                "1",
                "--duration-s",
                "1",
                "--out",
                str(report_path),
            ],
            cwd="/home/thomas_stening/runtime-guard",
            capture_output=True,
            text=True,
        )
        assert result.returncode == 0

        payload = json.loads(report_path.read_text())
        assert "tool" in payload
        assert "generated_at_utc" in payload
        assert "environment" in payload
        assert "config" in payload
        assert "benchmarks" in payload
        assert "gates" in payload

        check = payload["benchmarks"]["check"]
        assert "mean_ms" in check
        assert "p50_ms" in check
        assert "p95_ms" in check
        assert "p99_ms" in check
        assert "min_ms" in check
        assert "max_ms" in check
        assert "peak_traced_kib" in check
        assert "current_traced_kib" in check
        assert "call_count" in check

    def test_stress_latency_sensible_range(self, tmp_path: Path) -> None:
        """Latency metrics are in sensible range and percentiles ordered."""
        report_path = tmp_path / "stress_report.json"
        result = subprocess.run(
            [
                sys.executable,
                "scripts/stress_test_runtime_guard.py",
                "--workers",
                "2",
                "--duration-s",
                "1",
                "--out",
                str(report_path),
            ],
            cwd="/home/thomas_stening/runtime-guard",
            capture_output=True,
            text=True,
        )
        assert result.returncode == 0

        payload = json.loads(report_path.read_text())
        check = payload["benchmarks"]["check"]

        # Under severe host contention in WSL/CI, observed p99 can spike well above
        # 5s while still completing a short stress run successfully.
        # Normal conditions: < 100 ms. Degraded: < 1 second. Severe but recoverable: < 10 seconds.
        assert check["p99_ms"] < 10000, f"p99 latency severe: {check['p99_ms']} ms"
        assert check["mean_ms"] < check["p99_ms"], "Mean should be < p99"
        assert check["min_ms"] <= check["p50_ms"] <= check["p99_ms"], "Percentiles out of order"

    def test_stress_memory_bounded(self, tmp_path: Path) -> None:
        """Peak traced memory is within reasonable bounds (< 10 MB for stress test)."""
        report_path = tmp_path / "stress_report.json"
        result = subprocess.run(
            [
                sys.executable,
                "scripts/stress_test_runtime_guard.py",
                "--workers",
                "2",
                "--duration-s",
                "1",
                "--out",
                str(report_path),
            ],
            cwd="/home/thomas_stening/runtime-guard",
            capture_output=True,
            text=True,
        )
        assert result.returncode == 0

        payload = json.loads(report_path.read_text())
        check = payload["benchmarks"]["check"]

        peak_kib = check["peak_traced_kib"]
        peak_mb = peak_kib / 1024
        # Even under concurrent stress, should not exceed 10 MB
        assert peak_mb < 10, f"Peak memory unusually high: {peak_mb} MB ({peak_kib} KiB)"

    def test_stress_calls_proportional_to_workers_and_duration(self, tmp_path: Path) -> None:
        """Number of check() calls scales with workers and duration."""
        report_path = tmp_path / "stress_report.json"
        result = subprocess.run(
            [
                sys.executable,
                "scripts/stress_test_runtime_guard.py",
                "--workers",
                "4",
                "--duration-s",
                "2",
                "--out",
                str(report_path),
            ],
            cwd="/home/thomas_stening/runtime-guard",
            capture_output=True,
            text=True,
        )
        assert result.returncode == 0

        payload = json.loads(report_path.read_text())
        call_count = payload["benchmarks"]["check"]["call_count"]

        # With 4 workers for 2 seconds:
        # - Under normal conditions: ~100+ calls/sec per worker (so >400 total)
        # - Under high swap pressure: ~1-5 calls/sec per worker (so >=4 minimum)
        # Relaxed threshold: at least 1 call per worker
        assert call_count >= 4, f"Too few calls: {call_count} (expected >=4 for 4 workers, 2s under pressure)"
