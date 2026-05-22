from __future__ import annotations

from pathlib import Path


def test_guarded_cli_scripts_keep_import_failure_contract() -> None:
    repo_root = Path(__file__).resolve().parent.parent
    scripts_dir = repo_root / "scripts"

    guarded_scripts = sorted(
        path
        for path in scripts_dir.glob("*.py")
        if "_RUNTIME_GUARD_IMPORT_ERROR" in path.read_text(encoding="utf-8")
    )

    assert guarded_scripts, "expected at least one guarded CLI script"

    for script_path in guarded_scripts:
        content = script_path.read_text(encoding="utf-8")
        assert "runtime_guard import failed" in content, (
            f"{script_path.name} missing runtime_guard import-failure message"
        )
        assert "except OSError as exc" in content, (
            f"{script_path.name} missing top-level OSError classification"
        )


def test_guarded_cli_scripts_have_import_failure_regressions() -> None:
    repo_root = Path(__file__).resolve().parent.parent

    expected_import_failure_tests: dict[str, list[str]] = {
        "adoption_scorecard": [
            "tests/test_adoption_scorecard_cli.py",
            "tests/test_adoption_scorecard_config.py",
        ],
        "adoption_tracker_report": [
            "tests/test_adoption_tracker_report_cli.py",
            "tests/test_adoption_tracker_report_config.py",
        ],
        "aggregate_worker_reports": ["tests/test_aggregate_worker_reports.py"],
        "aggregate_workers": ["tests/test_aggregate_workers_cli.py"],
        "enforce_runtime_guard_all_repos": ["tests/test_enforce_runtime_guard_all_repos.py"],
        "repo_guard_fleet_report": ["tests/test_repo_guard_fleet_report.py"],
        "runtime_guard_repo_watcher": ["tests/test_runtime_guard_repo_watcher.py"],
        "seed_repo_autorun": ["tests/test_seed_repo_autorun.py"],
        "soc2_readiness_report": [
            "tests/test_soc2_readiness_report_cli.py",
            "tests/test_soc2_readiness_report_config.py",
        ],
        "stress_test_runtime_guard": ["tests/test_stress_runtime_guard.py"],
        "wsl_preflight": ["tests/test_wsl_preflight.py"],
    }

    for script_name, test_paths in expected_import_failure_tests.items():
        found = False
        for rel_path in test_paths:
            path = repo_root / rel_path
            assert path.exists(), f"missing expected test file: {rel_path}"
            content = path.read_text(encoding="utf-8")
            if "runtime_guard import failed" in content:
                found = True
                break

        assert found, (
            f"{script_name} missing runtime_guard import-failure regression "
            f"in expected tests: {', '.join(test_paths)}"
        )
