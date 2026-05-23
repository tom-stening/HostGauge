from __future__ import annotations

import ast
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


def test_guarded_cli_import_unavailable_branch_returns_one() -> None:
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
        marker = "runtime_guard import failed"
        assert marker in content, f"{script_path.name} missing import-failure marker"
        after_marker = content.split(marker, 1)[1]
        assert "return 1" in after_marker, (
            f"{script_path.name} import-unavailable path missing return 1"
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


def test_cli_scripts_have_parser_setup_oserror_regressions() -> None:
    repo_root = Path(__file__).resolve().parent.parent

    expected_parser_tests: dict[str, list[str]] = {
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
        "benchmark_runtime_guard": ["tests/test_benchmark_runtime_guard_cli.py"],
        "enforce_runtime_guard_all_repos": ["tests/test_enforce_runtime_guard_all_repos.py"],
        "repo_guard_fleet_report": ["tests/test_repo_guard_fleet_report.py"],
        "run_fleet_guard_cycle": ["tests/test_run_fleet_guard_cycle.py"],
        "runtime_guard_repo_watcher": ["tests/test_runtime_guard_repo_watcher.py"],
        "seed_repo_autorun": ["tests/test_seed_repo_autorun.py"],
        "soc2_audit_initiation_bundle": [
            "tests/test_soc2_audit_initiation_bundle_cli.py",
            "tests/test_soc2_audit_initiation_bundle_config.py",
        ],
        "soc2_audit_kickoff_pack": [
            "tests/test_soc2_audit_kickoff_pack_cli.py",
            "tests/test_soc2_audit_kickoff_pack_config.py",
        ],
        "soc2_readiness_report": [
            "tests/test_soc2_readiness_report_cli.py",
            "tests/test_soc2_readiness_report_config.py",
        ],
        "stress_test_runtime_guard": ["tests/test_stress_runtime_guard.py"],
        "training_certification_report": [
            "tests/test_training_certification_report_cli.py",
            "tests/test_training_certification_report_config.py",
        ],
        "validate_dask_integration": ["tests/test_validate_dask_integration_script.py"],
        "validate_integration_fleet": ["tests/test_validate_integration_fleet.py"],
        "validate_otel_integration": ["tests/test_validate_otel_integration_script.py"],
        "validate_polars_integration": ["tests/test_validate_polars_integration_script.py"],
        "validate_ray_integration": ["tests/test_validate_ray_integration_script.py"],
        "verify_fleet_artifact_lineage": ["tests/test_verify_fleet_artifact_lineage.py"],
        "wsl_preflight": ["tests/test_wsl_preflight.py"],
    }

    for script_name, test_paths in expected_parser_tests.items():
        found = False
        for rel_path in test_paths:
            path = repo_root / rel_path
            assert path.exists(), f"missing expected test file: {rel_path}"
            content = path.read_text(encoding="utf-8")
            if "bad parser" in content or "parser setup" in content:
                found = True
                break

        assert found, (
            f"{script_name} missing parser/setup OSError regression "
            f"in expected tests: {', '.join(test_paths)}"
        )


def test_cli_scripts_keep_top_level_error_classification_contract() -> None:
    repo_root = Path(__file__).resolve().parent.parent
    scripts_dir = repo_root / "scripts"

    # Critical CLI entrypoints expected to preserve deterministic top-level contracts:
    # OSError => return 2, unexpected Exception => return 1.
    expected_classification_scripts = [
        "adoption_scorecard.py",
        "adoption_tracker_report.py",
        "aggregate_worker_reports.py",
        "aggregate_workers.py",
        "benchmark_runtime_guard.py",
        "enforce_runtime_guard_all_repos.py",
        "repo_guard_fleet_report.py",
        "run_fleet_guard_cycle.py",
        "runtime_guard_repo_watcher.py",
        "seed_repo_autorun.py",
        "soc2_audit_initiation_bundle.py",
        "soc2_audit_kickoff_pack.py",
        "soc2_readiness_report.py",
        "stress_test_runtime_guard.py",
        "training_certification_report.py",
        "validate_dask_integration.py",
        "validate_integration_fleet.py",
        "validate_otel_integration.py",
        "validate_polars_integration.py",
        "validate_ray_integration.py",
        "verify_fleet_artifact_lineage.py",
        "wsl_preflight.py",
    ]

    for script_name in expected_classification_scripts:
        path = scripts_dir / script_name
        assert path.exists(), f"missing expected script: {script_name}"
        content = path.read_text(encoding="utf-8")

        assert "except OSError as exc:" in content, (
            f"{script_name} missing top-level OSError branch"
        )
        assert "return 2" in content.split("except OSError as exc:", 1)[1], (
            f"{script_name} OSError branch missing return 2"
        )

        assert "except Exception as exc:" in content, (
            f"{script_name} missing top-level Exception branch"
        )
        assert "return 1" in content.split("except Exception as exc:", 1)[1], (
            f"{script_name} Exception branch missing return 1"
        )


def test_json_capable_clis_keep_import_failure_json_stderr_parity_regressions() -> None:
    repo_root = Path(__file__).resolve().parent.parent

    expected_parity_tests: dict[str, str] = {
        "tests/test_benchmark_runtime_guard_cli.py": "benchmark failed: missing runtime_guard",
        "tests/test_stress_runtime_guard.py": "stress test failed: runtime_guard import failed",
        "tests/test_validate_ray_integration_script.py": "runtime_guard import failed",
        "tests/test_validate_dask_integration_script.py": "runtime_guard import failed",
        "tests/test_validate_polars_integration_script.py": "runtime_guard import failed",
        "tests/test_validate_otel_integration_script.py": "runtime_guard import failed",
    }

    for rel_path, import_error_marker in expected_parity_tests.items():
        path = repo_root / rel_path
        assert path.exists(), f"missing expected test file: {rel_path}"
        content = path.read_text(encoding="utf-8")

        assert "json = True" in content, (
            f"{rel_path} missing JSON-mode import-failure regression"
        )
        assert "json = False" in content, (
            f"{rel_path} missing stderr-mode import-failure regression"
        )
        assert import_error_marker in content, (
            f"{rel_path} missing import-failure assertion marker"
        )


def test_critical_cli_scripts_keep_io_failure_marker_contract() -> None:
    repo_root = Path(__file__).resolve().parent.parent
    scripts_dir = repo_root / "scripts"

    expected_scripts = [
        "adoption_scorecard.py",
        "adoption_tracker_report.py",
        "aggregate_worker_reports.py",
        "aggregate_workers.py",
        "benchmark_runtime_guard.py",
        "enforce_runtime_guard_all_repos.py",
        "repo_guard_fleet_report.py",
        "run_fleet_guard_cycle.py",
        "runtime_guard_repo_watcher.py",
        "seed_repo_autorun.py",
        "soc2_audit_initiation_bundle.py",
        "soc2_audit_kickoff_pack.py",
        "soc2_readiness_report.py",
        "stress_test_runtime_guard.py",
        "training_certification_report.py",
        "validate_dask_integration.py",
        "validate_integration_fleet.py",
        "validate_otel_integration.py",
        "validate_polars_integration.py",
        "validate_ray_integration.py",
        "verify_fleet_artifact_lineage.py",
        "wsl_preflight.py",
    ]

    for script_name in expected_scripts:
        path = scripts_dir / script_name
        assert path.exists(), f"missing expected script: {script_name}"
        content = path.read_text(encoding="utf-8")
        assert "I/O failed" in content, (
            f"{script_name} missing explicit I/O failure marker"
        )


def test_critical_cli_scripts_keep_runtime_failure_marker_contract() -> None:
    repo_root = Path(__file__).resolve().parent.parent
    scripts_dir = repo_root / "scripts"

    expected_scripts = [
        "adoption_scorecard.py",
        "adoption_tracker_report.py",
        "aggregate_worker_reports.py",
        "aggregate_workers.py",
        "benchmark_runtime_guard.py",
        "enforce_runtime_guard_all_repos.py",
        "repo_guard_fleet_report.py",
        "run_fleet_guard_cycle.py",
        "runtime_guard_repo_watcher.py",
        "seed_repo_autorun.py",
        "soc2_audit_initiation_bundle.py",
        "soc2_audit_kickoff_pack.py",
        "soc2_readiness_report.py",
        "stress_test_runtime_guard.py",
        "training_certification_report.py",
        "validate_dask_integration.py",
        "validate_integration_fleet.py",
        "validate_otel_integration.py",
        "validate_polars_integration.py",
        "validate_ray_integration.py",
        "verify_fleet_artifact_lineage.py",
        "wsl_preflight.py",
    ]

    for script_name in expected_scripts:
        path = scripts_dir / script_name
        assert path.exists(), f"missing expected script: {script_name}"
        content = path.read_text(encoding="utf-8")
        assert "failed" in content, (
            f"{script_name} missing explicit runtime failure marker"
        )


def test_key_reliability_suites_keep_json_failure_schema_assertions() -> None:
    repo_root = Path(__file__).resolve().parent.parent

    required_markers: dict[str, list[str]] = {
        "tests/test_run_fleet_guard_cycle.py": [
            "payload = json.loads",
            "payload.get(\"ok\") is False",
            "payload.get(\"errors\", [])",
        ],
        "tests/test_benchmark_runtime_guard_cli.py": [
            "payload = json.loads",
            "payload.get(\"ok\") is False",
            "payload.get(\"errors\", [])",
        ],
        "tests/test_stress_runtime_guard.py": [
            "payload = json.loads",
            "payload.get(\"ok\") is False",
            "payload.get(\"errors\", [])",
        ],
        "tests/test_validate_integration_fleet.py": [
            "payload = json.loads",
            "payload.get(\"ok\") is False",
            "payload.get(\"errors\", [])",
        ],
        "tests/test_verify_fleet_artifact_lineage.py": [
            "payload = json.loads",
            "payload.get(\"ok\") is False",
            "payload.get(\"errors",
        ],
        "tests/test_validate_ray_integration_script.py": [
            "payload = json.loads",
            "payload.get(\"api_importable\") is False",
            "payload.get(\"errors\", [])",
        ],
        "tests/test_validate_dask_integration_script.py": [
            "payload = json.loads",
            "payload.get(\"api_importable\") is False",
            "payload.get(\"errors\", [])",
        ],
        "tests/test_validate_polars_integration_script.py": [
            "payload = json.loads",
            "payload.get(\"api_importable\") is False",
            "payload.get(\"errors\", [])",
        ],
        "tests/test_validate_otel_integration_script.py": [
            "payload = json.loads",
            "payload.get(\"api_importable\") is False",
            "payload.get(\"errors\", [])",
        ],
    }

    for rel_path, markers in required_markers.items():
        path = repo_root / rel_path
        assert path.exists(), f"missing expected test file: {rel_path}"
        content = path.read_text(encoding="utf-8")
        for marker in markers:
            assert marker in content, f"{rel_path} missing JSON schema assertion marker: {marker}"


def test_runtime_report_suite_keeps_machine_readable_failure_gate_assertions() -> None:
    repo_root = Path(__file__).resolve().parent.parent

    required_markers: dict[str, list[str]] = {
        "tests/test_repo_guard_fleet_report.py": [
            "runtime = json.loads",
            "runtime.get(\"summary\", {})",
            "runtime.get(\"failed_gates\", [])",
            "error: runtime report generation failed",
            "test_validate_cli_configuration_rejects_empty_path_like_arguments",
            "test_validate_cli_configuration_rejects_empty_extension_specs",
        ],
    }

    for rel_path, markers in required_markers.items():
        path = repo_root / rel_path
        assert path.exists(), f"missing expected test file: {rel_path}"
        content = path.read_text(encoding="utf-8")
        for marker in markers:
            assert marker in content, (
                f"{rel_path} missing machine-readable failure-gate marker: {marker}"
            )


def test_json_capable_reliability_clis_keep_structured_failure_emission_markers() -> None:
    repo_root = Path(__file__).resolve().parent.parent
    scripts_dir = repo_root / "scripts"

    required_script_markers: dict[str, list[str]] = {
        "benchmark_runtime_guard.py": [
            "if args.json:",
            "json.dumps({\"ok\": False, \"errors\": [msg]}",
        ],
        "stress_test_runtime_guard.py": [
            "if args.json:",
            "json.dumps({\"ok\": False, \"errors\": [msg]}",
        ],
        "validate_integration_fleet.py": [
            "if args.json:",
            "json.dumps({\"ok\": False, \"errors\":",
        ],
        "verify_fleet_artifact_lineage.py": [
            "if args.json:",
            "\"ok\": False,",
            "lineage verification I/O failed:",
        ],
        "validate_ray_integration.py": [
            "if args.json:",
            "json.dumps(report, sort_keys=True)",
            "report[\"api_importable\"] = False",
        ],
        "validate_dask_integration.py": [
            "if args.json:",
            "json.dumps(report, sort_keys=True)",
            "report[\"api_importable\"] = False",
        ],
        "validate_polars_integration.py": [
            "if args.json:",
            "json.dumps(report, sort_keys=True)",
            "report[\"api_importable\"] = False",
        ],
        "validate_otel_integration.py": [
            "if args.json:",
            "json.dumps(report, sort_keys=True)",
            "report[\"api_importable\"] = False",
        ],
    }

    for script_name, markers in required_script_markers.items():
        path = scripts_dir / script_name
        assert path.exists(), f"missing expected script: {script_name}"
        content = path.read_text(encoding="utf-8")
        for marker in markers:
            assert marker in content, f"{script_name} missing JSON failure emission marker: {marker}"


def test_key_reliability_suites_keep_runtime_exception_regressions() -> None:
    repo_root = Path(__file__).resolve().parent.parent

    required_runtime_markers: dict[str, list[str]] = {
        "tests/test_adoption_scorecard_config.py": [
            "RuntimeError(\"scorecard boom\")",
            "adoption scorecard failed",
            "code == 1",
        ],
        "tests/test_adoption_tracker_report_config.py": [
            "RuntimeError(\"boom\")",
            "adoption tracker report failed",
            "code == 1",
        ],
        "tests/test_soc2_audit_initiation_bundle_config.py": [
            "RuntimeError(\"manifest boom\")",
            "audit initiation bundle failed",
            "code == 1",
        ],
        "tests/test_soc2_audit_kickoff_pack_config.py": [
            "RuntimeError(\"kickoff boom\")",
            "audit kickoff package failed",
            "code == 1",
        ],
        "tests/test_soc2_readiness_report_config.py": [
            "RuntimeError(\"soc2 boom\")",
            "soc2 readiness report failed",
            "code == 1",
        ],
        "tests/test_training_certification_report_config.py": [
            "RuntimeError(\"render boom\")",
            "training certification report failed",
            "code == 1",
        ],
        "tests/test_soc2_audit_initiation_bundle_cli.py": [
            "RuntimeError(\"boom\")",
            "audit initiation bundle failed",
            "result_code == 1",
        ],
        "tests/test_soc2_audit_kickoff_pack_cli.py": [
            "RuntimeError(\"boom\")",
            "audit kickoff package failed",
            "result_code == 1",
        ],
        "tests/test_soc2_readiness_report_cli.py": [
            "RuntimeError(\"boom\")",
            "soc2 readiness report failed",
            "result_code == 1",
        ],
        "tests/test_training_certification_report_cli.py": [
            "RuntimeError(\"boom\")",
            "training certification report failed",
            "result_code == 1",
        ],
        "tests/test_wsl_preflight.py": [
            "RuntimeError(\"diagnose boom\")",
            "error: wsl preflight failed",
            "rc == 1",
        ],
        "tests/test_adoption_scorecard_cli.py": [
            "RuntimeError(\"boom\")",
            "adoption scorecard failed",
            "result_code == 1",
        ],
        "tests/test_adoption_tracker_report_cli.py": [
            "RuntimeError(\"boom\")",
            "adoption tracker report failed",
            "result_code == 1",
        ],
        "tests/test_run_fleet_guard_cycle.py": [
            "RuntimeError(\"boom\")",
            "payload.get(\"ok\") is False",
            "result_code == 1",
        ],
        "tests/test_repo_guard_fleet_report.py": [
            "RuntimeError(\"boom\")",
            "runtime report generation failed",
            "result_code == 1",
        ],
        "tests/test_enforce_runtime_guard_all_repos.py": [
            "RuntimeError(\"boom\")",
            "error: enforcement failed",
            "code == 1",
        ],
        "tests/test_runtime_guard_repo_watcher.py": [
            "test_main_returns_1_when_runtime_guard_constructor_raises",
            "error: watcher failed",
            "module.main() == 1",
        ],
        "tests/test_seed_repo_autorun.py": [
            "test_main_returns_1_when_content_generation_raises",
            "repo autostart seeding failed",
            "code == 1",
        ],
        "tests/test_aggregate_worker_reports.py": [
            "test_returns_1_when_runtime_guard_import_unavailable",
            "aggregate worker reports failed",
            "RuntimeError(\"boom\")",
            "code == 1",
        ],
        "tests/test_aggregate_workers_cli.py": [
            "test_main_returns_1_when_aggregation_raises_unexpected_exception",
            "aggregate workers failed",
            "code == 1",
        ],
        "tests/test_benchmark_runtime_guard_cli.py": [
            "RuntimeError(\"boom\")",
            "benchmark failed",
            "result_code == 1",
        ],
        "tests/test_stress_runtime_guard.py": [
            "RuntimeError(\"boom\")",
            "stress test failed",
            "result_code == 1",
        ],
        "tests/test_validate_integration_fleet.py": [
            "integration fleet validation failed",
            "payload.get(\"ok\") is False",
            "module.main() == 1",
        ],
        "tests/test_verify_fleet_artifact_lineage.py": [
            "lineage verification failed",
            "payload.get(\"ok\") is False",
            "result_code == 1",
            "test_validate_cli_configuration_rejects_empty_artifact_path_like_arguments",
            "test_main_returns_2_for_empty_artifact_path_like_config",
        ],
        "tests/test_validate_ray_integration_script.py": [
            "runtime guard validation failed",
            "RuntimeError(\"boom\")",
            "ray integration validation failed: boom",
            "result_code == 1",
        ],
        "tests/test_validate_dask_integration_script.py": [
            "runtime guard validation failed",
            "RuntimeError(\"boom\")",
            "dask integration validation failed: boom",
            "result_code == 1",
        ],
        "tests/test_validate_polars_integration_script.py": [
            "runtime guard validation failed",
            "RuntimeError(\"boom\")",
            "polars integration validation failed: boom",
            "result_code == 1",
        ],
        "tests/test_validate_otel_integration_script.py": [
            "runtime guard validation failed",
            "RuntimeError(\"boom\")",
            "otel integration validation failed: boom",
            "result_code == 1",
        ],
        "tests/test_pytest_low_memory_script.py": [
            "RuntimeError(\"boom\")",
            "low-memory pytest failed: boom",
            "result_code == 1",
        ],
    }

    for rel_path, markers in required_runtime_markers.items():
        path = repo_root / rel_path
        assert path.exists(), f"missing expected test file: {rel_path}"
        content = path.read_text(encoding="utf-8")
        for marker in markers:
            assert marker in content, f"{rel_path} missing runtime regression marker: {marker}"


def test_key_cli_scripts_keep_output_file_write_contract_tests() -> None:
    """Guard against drift in --output file-write contract tests.

    Every script with a --output flag must have at least one test that:
    - passes --output <path> end-to-end
    - reads the written file with read_text()
    - parses it with json.loads() or asserts written keys
    """
    repo_root = Path(__file__).resolve().parent.parent

    required_write_markers: dict[str, list[str]] = {
        "tests/test_adoption_scorecard_cli.py": [
            "output_path",
            "output_path.read_text",
            "written",
        ],
        "tests/test_aggregate_worker_reports.py": [
            "output_path",
            "output_path.read_text",
            "written",
        ],
        "tests/test_aggregate_workers_cli.py": [
            "output_path",
            "output_path.read_text",
            "written",
        ],
        "tests/test_adoption_tracker_report_cli.py": [
            "output_path",
            "output_path.read_text",
            "written",
        ],
        "tests/test_soc2_readiness_report_cli.py": [
            "output_path",
            "output_path.read_text",
            "written",
        ],
        "tests/test_training_certification_report_cli.py": [
            "output_path",
            "output_path.read_text",
            "written",
        ],
        "tests/test_validate_integration_fleet.py": [
            "output_path",
            "output_path.read_text",
            "written",
        ],
    }

    for rel_path, markers in required_write_markers.items():
        path = repo_root / rel_path
        assert path.exists(), f"missing expected test file: {rel_path}"
        content = path.read_text(encoding="utf-8")
        for marker in markers:
            assert marker in content, (
                f"{rel_path} missing --output file-write contract marker: {marker!r}"
            )


def test_key_cli_scripts_keep_out_file_write_contract_tests() -> None:
    """Guard against drift in --out file-write contract tests."""
    repo_root = Path(__file__).resolve().parent.parent

    required_write_markers: dict[str, list[str]] = {
        "tests/test_benchmark_runtime_guard_cli.py": [
            "out =",
            "read_text",
            "written",
        ],
        "tests/test_stress_runtime_guard.py": [
            "--out",
            "read_text",
            "payload",
        ],
    }

    for rel_path, markers in required_write_markers.items():
        path = repo_root / rel_path
        assert path.exists(), f"missing expected test file: {rel_path}"
        content = path.read_text(encoding="utf-8")
        for marker in markers:
            assert marker in content, (
                f"{rel_path} missing --out file-write contract marker: {marker!r}"
            )


def test_fleet_cycle_suite_keeps_child_output_wiring_markers() -> None:
    """Guard orchestration wiring for child report output paths."""
    repo_root = Path(__file__).resolve().parent.parent
    rel_path = "tests/test_run_fleet_guard_cycle.py"
    path = repo_root / rel_path

    assert path.exists(), f"missing expected test file: {rel_path}"
    content = path.read_text(encoding="utf-8")

    required_markers = [
        "--report-path",
        "--output",
        "test_build_step_commands_preserves_child_output_path_wiring",
    ]

    for marker in required_markers:
        assert marker in content, (
            f"{rel_path} missing fleet-cycle output wiring marker: {marker!r}"
        )


def test_fleet_cycle_suite_has_no_nested_test_functions() -> None:
    """Prevent silently skipped tests caused by nested test defs."""
    repo_root = Path(__file__).resolve().parent.parent
    rel_path = "tests/test_run_fleet_guard_cycle.py"
    path = repo_root / rel_path

    assert path.exists(), f"missing expected test file: {rel_path}"
    content = path.read_text(encoding="utf-8")

    assert "\n    def test_" not in content, (
        f"{rel_path} contains nested test defs that pytest will not collect"
    )


def test_validate_integration_fleet_suite_has_no_nested_test_functions() -> None:
    """Prevent silently skipped tests caused by nested test defs."""
    repo_root = Path(__file__).resolve().parent.parent
    rel_path = "tests/test_validate_integration_fleet.py"
    path = repo_root / rel_path

    assert path.exists(), f"missing expected test file: {rel_path}"
    content = path.read_text(encoding="utf-8")

    assert "\n    def test_" not in content, (
        f"{rel_path} contains nested test defs that pytest will not collect"
    )


def test_all_test_modules_have_no_nested_test_functions() -> None:
    """Global guardrail against silently uncollected nested tests."""
    repo_root = Path(__file__).resolve().parent.parent
    test_files = sorted((repo_root / "tests").glob("test_*.py"))

    assert test_files, "expected at least one test module"

    nested_hits: list[str] = []

    for path in test_files:
        content = path.read_text(encoding="utf-8")
        tree = ast.parse(content)

        class _Visitor(ast.NodeVisitor):
            def __init__(self) -> None:
                self.parents: list[ast.AST] = []

            def visit_FunctionDef(self, node: ast.FunctionDef) -> None:
                if self.parents and node.name.startswith("test_"):
                    nested_hits.append(f"{path.relative_to(repo_root)}:{node.lineno}:{node.name}")
                self.parents.append(node)
                self.generic_visit(node)
                self.parents.pop()

            def visit_AsyncFunctionDef(self, node: ast.AsyncFunctionDef) -> None:
                if self.parents and node.name.startswith("test_"):
                    nested_hits.append(f"{path.relative_to(repo_root)}:{node.lineno}:{node.name}")
                self.parents.append(node)
                self.generic_visit(node)
                self.parents.pop()

        _Visitor().visit(tree)

    assert not nested_hits, (
        "found nested test definitions that pytest will not collect: "
        + ", ".join(nested_hits)
    )


def test_fleet_cycle_suite_keeps_lineage_command_assembly_markers() -> None:
    """Protect lineage verify command normalization and argv-shape contracts."""
    repo_root = Path(__file__).resolve().parent.parent
    rel_path = "tests/test_run_fleet_guard_cycle.py"
    path = repo_root / rel_path

    assert path.exists(), f"missing expected test file: {rel_path}"
    content = path.read_text(encoding="utf-8")

    required_markers = [
        "test_build_lineage_verify_command_normalizes_key_id_values",
        "test_build_lineage_verify_command_keeps_flag_value_adjacency",
        "test_build_lineage_verify_command_omits_signature_key_when_verification_disabled",
        "--signature-public-key",
        "--expected-report-allowed-key-id",
    ]

    for marker in required_markers:
        assert marker in content, (
            f"{rel_path} missing lineage command assembly marker: {marker!r}"
        )


def test_fleet_cycle_suite_keeps_step_command_policy_wiring_markers() -> None:
    """Protect integration step-command signature policy wiring contracts."""
    repo_root = Path(__file__).resolve().parent.parent
    rel_path = "tests/test_run_fleet_guard_cycle.py"
    path = repo_root / rel_path

    assert path.exists(), f"missing expected test file: {rel_path}"
    content = path.read_text(encoding="utf-8")

    required_markers = [
        "test_build_step_commands_omits_integration_signature_key_without_verification",
        "test_build_step_commands_normalizes_integration_allowed_key_ids",
        "test_build_step_commands_normalizes_runtime_extension_rss_specs",
        "test_validate_cli_configuration_rejects_invalid_path_like_arguments",
        "test_build_step_commands_normalizes_path_like_arguments",
        "--report-signature-public-key",
        "--report-allowed-key-id",
        "--fail-on-extension-rss",
        "--integration-fallback-report-dir",
    ]

    for marker in required_markers:
        assert marker in content, (
            f"{rel_path} missing step command policy wiring marker: {marker!r}"
        )


def test_benchmark_and_stress_suites_keep_out_path_config_validation_markers() -> None:
    """Protect whitespace-safe out-path config validation in reliability benchmark CLIs."""
    repo_root = Path(__file__).resolve().parent.parent

    required_markers: dict[str, list[str]] = {
        "tests/test_benchmark_runtime_guard_cli.py": [
            "test_validate_cli_configuration_rejects_whitespace_out_path",
            "--out must be a non-empty string path when provided",
        ],
        "tests/test_stress_runtime_guard.py": [
            "test_validate_cli_configuration_rejects_whitespace_out_path",
            "--out must be a non-empty string path when provided",
        ],
    }

    for rel_path, markers in required_markers.items():
        path = repo_root / rel_path
        assert path.exists(), f"missing expected test file: {rel_path}"
        content = path.read_text(encoding="utf-8")
        for marker in markers:
            assert marker in content, (
                f"{rel_path} missing out-path config validation marker: {marker!r}"
            )


def test_validate_integration_fleet_suite_keeps_signature_policy_forwarding_markers() -> None:
    """Protect report-signature policy normalization in fleet payload assembly."""
    repo_root = Path(__file__).resolve().parent.parent
    rel_path = "tests/test_validate_integration_fleet.py"
    path = repo_root / rel_path

    assert path.exists(), f"missing expected test file: {rel_path}"
    content = path.read_text(encoding="utf-8")

    required_markers = [
        "test_build_payload_normalizes_and_forwards_report_allowed_key_ids",
        "test_component_from_report_trims_signature_public_key_before_verification",
        "test_validate_cli_configuration_rejects_invalid_path_like_arguments",
        "test_main_returns_2_for_invalid_fallback_report_dir_config",
        "report_allowed_key_ids=[\" key-a \", \"\", \"   \", \"key-b\", \"key-a\"]",
        "signature_public_key=\" /tmp/public.pem \"",
        "--fallback-report-dir must be a non-empty string path",
        "captured_allowed_keys",
        "keys == {\"key-a\", \"key-b\"}",
    ]

    for marker in required_markers:
        assert marker in content, (
            f"{rel_path} missing signature policy forwarding marker: {marker!r}"
        )
