#!/usr/bin/env python3
"""Run pytest in small batches to reduce peak memory pressure.

This helper is intended for large suites on constrained environments (for
example WSL + editor + browser workloads) where running the entire suite in a
single process can cause OOM-related instability.
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path
from typing import Any


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Run pytest in low-memory file batches")
    parser.add_argument(
        "--tests-root",
        default="tests",
        help="Directory containing test files (default: tests)",
    )
    parser.add_argument(
        "--pattern",
        default="test_*.py",
        help="Glob pattern for test file discovery (default: test_*.py)",
    )
    parser.add_argument(
        "--batch-size",
        type=int,
        default=25,
        help="Number of test files per pytest process (default: 25)",
    )
    parser.add_argument(
        "--max-batches",
        type=int,
        default=0,
        help="Optional cap on number of batches to run (0 means all)",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Print planned batches without executing pytest",
    )
    parser.add_argument(
        "--json",
        action="store_true",
        help="Emit machine-readable JSON summary",
    )
    parser.add_argument(
        "--resume",
        action="store_true",
        help="Resume from last completed batch recorded in --state-file",
    )
    parser.add_argument(
        "--state-file",
        default=".runtime_guard_pytest_low_memory_state.json",
        help=(
            "Path to persisted batch progress state "
            "(default: .runtime_guard_pytest_low_memory_state.json)"
        ),
    )
    parser.add_argument(
        "--clear-state",
        action="store_true",
        help="Clear any existing --state-file before execution",
    )
    parser.add_argument(
        "pytest_args",
        nargs=argparse.REMAINDER,
        help="Extra args passed to pytest (prefix with --)",
    )
    return parser


def _validate_cli_configuration(args: argparse.Namespace) -> list[str]:
    errors: list[str] = []

    tests_root = getattr(args, "tests_root", "")
    if not isinstance(tests_root, str) or not tests_root.strip():
        errors.append("--tests-root must be a non-empty string path")

    pattern = getattr(args, "pattern", "")
    if not isinstance(pattern, str) or not pattern.strip():
        errors.append("--pattern must be a non-empty string")

    batch_size = getattr(args, "batch_size", 0)
    if not isinstance(batch_size, int) or isinstance(batch_size, bool) or batch_size <= 0:
        errors.append("--batch-size must be a positive integer")

    max_batches = getattr(args, "max_batches", 0)
    if not isinstance(max_batches, int) or isinstance(max_batches, bool) or max_batches < 0:
        errors.append("--max-batches must be a non-negative integer")

    dry_run = getattr(args, "dry_run", False)
    if not isinstance(dry_run, bool):
        errors.append("--dry-run flag must be boolean")

    json_output = getattr(args, "json", False)
    if not isinstance(json_output, bool):
        errors.append("--json flag must be boolean")

    resume = getattr(args, "resume", False)
    if not isinstance(resume, bool):
        errors.append("--resume flag must be boolean")

    clear_state = getattr(args, "clear_state", False)
    if not isinstance(clear_state, bool):
        errors.append("--clear-state flag must be boolean")

    state_file = getattr(args, "state_file", "")
    if not isinstance(state_file, str) or not state_file.strip():
        errors.append("--state-file must be a non-empty string path")

    return errors


def _discover_test_files(tests_root: Path, pattern: str) -> list[Path]:
    return sorted(path for path in tests_root.rglob(pattern) if path.is_file())


def _chunk(items: list[Path], size: int) -> list[list[Path]]:
    return [items[idx : idx + size] for idx in range(0, len(items), size)]


def _sanitize_pytest_args(raw_args: list[str]) -> list[str]:
    args = list(raw_args)
    if args and args[0] == "--":
        args = args[1:]
    return args


def _plan_signature(
    *,
    tests_root: str,
    pattern: str,
    batch_size: int,
    max_batches: int,
    files: list[Path],
    pytest_args: list[str],
) -> str:
    payload = {
        "tests_root": tests_root,
        "pattern": pattern,
        "batch_size": batch_size,
        "max_batches": max_batches,
        "files": [str(path) for path in files],
        "pytest_args": list(pytest_args),
    }
    return json.dumps(payload, sort_keys=True, separators=(",", ":"))


def _load_state(path: Path) -> dict[str, Any] | None:
    if not path.exists():
        return None
    raw = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(raw, dict):
        return None
    return raw


def _write_state(path: Path, payload: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def _run_batch(repo_root: Path, files: list[Path], pytest_args: list[str]) -> int:
    cmd = [sys.executable, "-m", "pytest", *[str(path) for path in files], *pytest_args]
    result = subprocess.run(cmd, cwd=repo_root, check=False)
    return int(result.returncode)


def _emit(payload: dict[str, Any], *, as_json: bool) -> None:
    if as_json:
        print(json.dumps(payload, indent=2, sort_keys=True))
        return

    if payload.get("ok"):
        print(
            "ok: "
            f"files={payload.get('files_discovered', 0)} "
            f"batches={payload.get('batches_total', 0)} "
            f"executed={payload.get('batches_executed', 0)}"
        )
    else:
        for row in payload.get("errors", []):
            print(f"error: {row}", file=sys.stderr)


def main() -> int:
    try:
        args = _build_parser().parse_args()

        config_errors = _validate_cli_configuration(args)
        if config_errors:
            _emit({"ok": False, "errors": config_errors}, as_json=bool(getattr(args, "json", False)))
            return 2

        repo_root = Path(__file__).resolve().parent.parent
        tests_root = repo_root / str(args.tests_root)
        if not tests_root.exists():
            _emit(
                {
                    "ok": False,
                    "errors": [f"tests root not found: {tests_root}"],
                },
                as_json=args.json,
            )
            return 2

        discovered = _discover_test_files(tests_root, str(args.pattern))
        if not discovered:
            _emit(
                {
                    "ok": False,
                    "errors": ["no test files discovered for configured pattern"],
                },
                as_json=args.json,
            )
            return 2

        pytest_args = _sanitize_pytest_args(list(args.pytest_args))
        if not pytest_args:
            pytest_args = ["-q"]

        state_path = repo_root / str(args.state_file)
        if args.clear_state and state_path.exists():
            state_path.unlink()

        batches = _chunk(discovered, int(args.batch_size))
        if int(args.max_batches) > 0:
            batches = batches[: int(args.max_batches)]

        plan_signature = _plan_signature(
            tests_root=str(args.tests_root),
            pattern=str(args.pattern),
            batch_size=int(args.batch_size),
            max_batches=int(args.max_batches),
            files=discovered,
            pytest_args=pytest_args,
        )

        start_batch = 1
        state_status = "none"
        if args.resume:
            state = _load_state(state_path)
            if isinstance(state, dict):
                state_sig = state.get("plan_signature")
                completed = state.get("completed_batches")
                if state_sig == plan_signature and isinstance(completed, int) and completed >= 0:
                    start_batch = min(len(batches) + 1, completed + 1)
                    state_status = "resumed"
                else:
                    state_status = "ignored"
                    start_batch = 1

        if args.dry_run:
            _emit(
                {
                    "ok": True,
                    "dry_run": True,
                    "files_discovered": len(discovered),
                    "batches_total": len(batches),
                    "batches_executed": 0,
                    "resume_start_batch": start_batch,
                    "state_status": state_status,
                },
                as_json=args.json,
            )
            return 0

        executed = 0
        if start_batch > len(batches):
            _emit(
                {
                    "ok": True,
                    "files_discovered": len(discovered),
                    "batches_total": len(batches),
                    "batches_executed": 0,
                    "resume_start_batch": start_batch,
                    "state_status": state_status,
                },
                as_json=args.json,
            )
            return 0

        for idx, batch in enumerate(batches, start=1):
            if idx < start_batch:
                continue
            print(f"[batch {idx}/{len(batches)}] files={len(batch)}", file=sys.stderr)
            result_code = _run_batch(repo_root, batch, pytest_args)
            executed += 1
            if result_code != 0:
                _write_state(
                    state_path,
                    {
                        "completed_batches": idx - 1,
                        "plan_signature": plan_signature,
                    },
                )
                _emit(
                    {
                        "ok": False,
                        "errors": [
                            f"pytest batch {idx} failed with exit code {result_code}",
                        ],
                        "files_discovered": len(discovered),
                        "batches_total": len(batches),
                        "batches_executed": executed,
                        "resume_start_batch": start_batch,
                        "state_status": state_status,
                    },
                    as_json=args.json,
                )
                return 1

            _write_state(
                state_path,
                {
                    "completed_batches": idx,
                    "plan_signature": plan_signature,
                },
            )

        if state_path.exists():
            state_path.unlink()

        _emit(
            {
                "ok": True,
                "files_discovered": len(discovered),
                "batches_total": len(batches),
                "batches_executed": executed,
                "resume_start_batch": start_batch,
                "state_status": state_status,
            },
            as_json=args.json,
        )
        return 0
    except OSError as exc:
        print(f"error: low-memory pytest I/O failed: {exc}", file=sys.stderr)
        return 2
    except Exception as exc:
        print(f"error: low-memory pytest failed: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())