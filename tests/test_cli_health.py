from __future__ import annotations

import json
import sys

from conftest import run_cli


def test_health_command_reports_a_ready_development_environment() -> None:
    result = run_cli("health", "--json")

    assert result.returncode == 0, result.stderr
    report = json.loads(result.stdout)
    assert report["status"] == "ok"
    assert (
        report["python_version"]
        == f"{sys.version_info.major}.{sys.version_info.minor}.{sys.version_info.micro}"
    )
    assert report["dependencies"]["pydantic"] == "2.14.3"
