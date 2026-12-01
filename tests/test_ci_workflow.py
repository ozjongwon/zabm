"""Structural validation of the CI workflow per issue #6.

The workflow is infrastructure with observable behavior: which events trigger
it, which actions run and how they are pinned, which environment it builds,
and which quality gates must pass before a change is merged. These tests pin
those decisions so drift (an unpinned action, a skipped gate, an unlocked
dependency install) fails in pytest rather than in CI.
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any, cast

import pytest
import yaml

REPO_ROOT = Path(__file__).resolve().parents[1]
WORKFLOW_PATH = REPO_ROOT / ".github" / "workflows" / "ci.yml"
MAKEFILE_PATH = REPO_ROOT / "Makefile"
INSTALLER_PATH = REPO_ROOT / "scripts" / "install-dev.sh"

EXPECTED_TRIGGERS = {"push", "pull_request"}
EXPECTED_GATES = ("health", "lint", "typecheck", "test")


def pinned_uv_version() -> str:
    """Read the pinned uv version from the bootstrap installer (source of truth)."""
    match = re.search(
        r'^readonly UV_VERSION="([^"]+)"$',
        INSTALLER_PATH.read_text(encoding="utf-8"),
        re.MULTILINE,
    )
    if match is None:
        pytest.fail("scripts/install-dev.sh no longer pins UV_VERSION")
    return match.group(1)


def load_workflow() -> dict[str, Any]:
    if not WORKFLOW_PATH.exists():
        pytest.fail(f"missing CI workflow: {WORKFLOW_PATH.relative_to(REPO_ROOT)}")
    loaded = yaml.safe_load(WORKFLOW_PATH.read_text(encoding="utf-8"))
    if not isinstance(loaded, dict):
        pytest.fail("CI workflow must deserialize to a mapping")
    return cast(dict[str, Any], loaded)


def steps_of(job: object, label: str) -> list[dict[str, Any]]:
    if not isinstance(job, dict):
        pytest.fail(f"'{label}' job must be a mapping")
    steps = cast(dict[str, Any], job).get("steps")
    if not isinstance(steps, list):
        pytest.fail(f"'{label}' job must define steps")
    typed_steps: list[dict[str, Any]] = []
    for step in cast("list[Any]", steps):
        if not isinstance(step, dict):
            pytest.fail(f"'{label}' job steps must be mappings")
        typed_steps.append(cast(dict[str, Any], step))
    return typed_steps


def jobs_of(workflow: dict[str, Any]) -> dict[str, Any]:
    jobs = workflow.get("jobs")
    if not isinstance(jobs, dict) or not jobs:
        pytest.fail("workflow must define jobs")
    return cast(dict[str, Any], jobs)


def setup_uv_step(workflow: dict[str, Any]) -> dict[str, Any]:
    for step in job_steps(workflow, "verify"):
        if "astral-sh/setup-uv" in str(step.get("uses", "")):
            return step
    pytest.fail("verify job must run astral-sh/setup-uv")


def job_steps(workflow: dict[str, Any], job_key: str) -> list[dict[str, Any]]:
    jobs = workflow.get("jobs")
    if not isinstance(jobs, dict) or job_key not in jobs:
        pytest.fail(f"workflow must define a '{job_key}' job")
    return steps_of(cast(dict[str, Any], jobs)[job_key], job_key)


def step_names(steps: list[dict[str, Any]]) -> list[str]:
    return [str(step["name"]) for step in steps if "name" in step]


def gate_steps(workflow: dict[str, Any]) -> list[str]:
    return step_names(job_steps(workflow, "verify")[-len(EXPECTED_GATES) :])


def job_timeout_minutes(workflow: dict[str, Any], job_key: str) -> Any:
    jobs = workflow.get("jobs")
    assert isinstance(jobs, dict) and job_key in jobs, jobs
    job = cast(dict[str, Any], jobs)[job_key]
    assert isinstance(job, dict), job
    return cast(dict[str, Any], job).get("timeout-minutes")


def test_workflow_runs_on_push_and_pull_request() -> None:
    on_section = load_workflow().get("on")
    assert isinstance(on_section, dict), on_section
    assert set(cast(dict[str, Any], on_section)) >= EXPECTED_TRIGGERS


def test_workflow_pins_a_recent_linux_runner() -> None:
    jobs = jobs_of(load_workflow())
    runners = [cast(dict[str, Any], job).get("runs-on") for job in jobs.values()]
    assert runners
    for runner in runners:
        assert isinstance(runner, str) and "ubuntu-24.04" in runner, runner


def test_third_party_actions_are_pinned_to_major_versions() -> None:
    jobs = jobs_of(load_workflow())
    pinned: list[str] = []
    for job in jobs.values():
        for step in steps_of(job, "workflow"):
            uses = step.get("uses")
            if uses is not None:
                pinned.append(str(uses))
    assert pinned, "workflow should use actions"
    for action in pinned:
        assert action.count("@") == 1, action
        ref = action.split("@", 1)[1]
        assert ref.startswith("v"), action
        assert ref[1:2].isdigit(), f"version pin required: {action}"


def test_setup_uv_matches_the_pinned_installer_version() -> None:
    with_block = cast(dict[str, Any], setup_uv_step(load_workflow()).get("with") or {})
    assert with_block.get("version") == pinned_uv_version()


def test_setup_uv_pins_the_managed_python_version() -> None:
    python_version = (REPO_ROOT / ".python-version").read_text(encoding="utf-8").strip()
    with_block = cast(dict[str, Any], setup_uv_step(load_workflow()).get("with") or {})
    assert with_block.get("python-version") == python_version


def test_dependencies_install_from_the_locked_uv_environment() -> None:
    install_steps = [
        str(step.get("run", ""))
        for step in job_steps(load_workflow(), "verify")
        if "uv sync" in str(step.get("run", ""))
    ]
    assert install_steps, "verify job must install dependencies with uv sync"
    assert all("--locked" in command for command in install_steps)


def test_workflow_downloads_the_source_pack_before_the_test_gate() -> None:
    """Locator validation in the evaluation-set tests needs the real source PDFs."""
    verify_steps = job_steps(load_workflow(), "verify")
    names = step_names(verify_steps)
    assert "download" in names, names
    assert names.index("download") < names.index("test"), names
    download_step = verify_steps[names.index("download")]
    assert "make download" in str(download_step.get("run", ""))


def test_workflow_runs_the_health_lint_typecheck_and_test_gates() -> None:
    gates = gate_steps(load_workflow())
    assert gates == list(EXPECTED_GATES), gates


def test_verify_job_runs_under_an_explicit_timeout() -> None:
    timeout = job_timeout_minutes(load_workflow(), "verify")
    assert isinstance(timeout, int), timeout
    assert 0 < timeout <= 60, timeout


def test_readme_carries_the_ci_status_badge() -> None:
    readme = (REPO_ROOT / "README.md").read_text(encoding="utf-8")
    badge_pattern = (
        r"\[!\[CI\]\(https://github\.com/ozjongwon/zabm/actions/workflows/"
        r"ci\.yml/badge\.svg\)\]\(https://github\.com/ozjongwon/zabm/actions/"
        r"workflows/ci\.yml\)"
    )
    assert re.search(badge_pattern, readme), "README must link the CI badge"


def test_test_gate_runs_make_test_fast() -> None:
    """CI runs the fast suite; the slow subprocess tests stay a local gate (#21)."""
    test_step = next(
        (step for step in job_steps(load_workflow(), "verify") if step_names([step]) == ["test"]),
        None,
    )
    assert test_step is not None, "verify job must have a 'test' step"
    test_command = str(test_step.get("run", ""))
    assert re.search(r"\bmake\s+test-fast\b", test_command), test_command


def test_makefile_maps_test_fast_to_not_slow_and_verify_keeps_the_full_suite() -> None:
    makefile = MAKEFILE_PATH.read_text(encoding="utf-8")
    fast_match = re.search(r"^test-fast:\n\t(\S.*)$", makefile, re.MULTILINE)
    assert fast_match is not None, "Makefile must define a test-fast target"
    assert '-m "not slow"' in fast_match.group(1), fast_match.group(1)
    full_match = re.search(r"^test:\n\t(\S.*)$", makefile, re.MULTILINE)
    assert full_match is not None, "Makefile must define a test target"
    assert "not slow" not in full_match.group(1), full_match.group(1)
    verify_match = re.search(r"^verify: (.+)$", makefile, re.MULTILINE)
    assert verify_match is not None, "Makefile must define a verify target"
    assert "test" in verify_match.group(1).split(), verify_match.group(1)
