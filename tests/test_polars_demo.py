"""Run the Polars demo against the real library when it is installed."""

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

_REPO_ROOT = Path(__file__).resolve().parent.parent


@pytest.mark.parametrize("scenario", ["light", "realistic"])
def test_polars_demo_runs(tmp_path: Path, scenario: str) -> None:
    pytest.importorskip("polars")
    out = tmp_path / "scorecard.json"
    args = ["--workload-size", "1", "--scenario", scenario, "--output-scorecard", str(out)]
    result = subprocess.run(
        [sys.executable, "examples/polars_integration_demo.py", *args],
        cwd=_REPO_ROOT,
        env={**os.environ, "PYTHONPATH": str(_REPO_ROOT / "src")},
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert result.returncode == 0, result.stderr
    payload = json.loads(out.read_text(encoding="utf-8"))
    assert payload["ok"] is True
    assert "polars_hooks_installed" in payload["team_record"]["evidence"]
