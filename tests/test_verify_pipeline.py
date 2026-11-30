"""Structural validation of the fresh-clone verify pipeline per issue #20.

The evaluation-set tests validate source locators against real page counts read
from the gitignored ``pdf-doc/`` directory, so a fresh clone cannot pass them
until the source pack is present. Three places must agree on the fix and stay
agreed: ``make verify`` runs the (idempotent, hash-verified) download before the
test gate, the development installer does the same before its pytest smoke
check, and the documented quickstarts state the requirement. These tests pin
that decision so drift fails in pytest rather than on the next fresh clone.
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]
MAKEFILE_PATH = REPO_ROOT / "Makefile"
INSTALLER_PATH = REPO_ROOT / "scripts" / "install-dev.sh"
README_PATH = REPO_ROOT / "README.md"
HANDOFF_PATH = REPO_ROOT / "docs" / "operational-handoff.md"
BOOTSTRAP_PATH = REPO_ROOT / "docs" / "development-bootstrap-acceptance.md"
VERIFY_PREREQUISITES = ("download", "health", "lint", "typecheck", "test")


def shell_function(source: str, name: str) -> str:
    """Return the body of a shell function, failing the test if it is absent."""
    match = re.search(rf"^{name}\(\) \{{\n(.*?)^\}}$", source, re.MULTILINE | re.DOTALL)
    if match is None:
        pytest.fail(f"expected a {name}() function in the installer")
    return match.group(1)


def test_verify_runs_download_before_the_test_gate() -> None:
    makefile = MAKEFILE_PATH.read_text(encoding="utf-8")
    match = re.search(r"^verify: (.+)$", makefile, re.MULTILINE)
    assert match is not None, "Makefile must define a verify target"
    prerequisites = match.group(1).split()
    assert prerequisites == list(VERIFY_PREREQUISITES), prerequisites
    assert prerequisites.index("download") < prerequisites.index("test")


def test_verify_download_target_uses_the_source_pack_downloader() -> None:
    makefile = MAKEFILE_PATH.read_text(encoding="utf-8")
    match = re.search(r"^download:\n\t(\S.*)$", makefile, re.MULTILINE)
    assert match is not None, "Makefile must define a download target"
    assert "download-sources.sh" in match.group(1)


def test_installer_verifies_the_source_pack_before_its_pytest_smoke_check() -> None:
    installer = INSTALLER_PATH.read_text(encoding="utf-8")
    smoke_checks = shell_function(installer, "run_smoke_checks")
    prepare = shell_function(installer, "prepare_source_pack_for_tests")
    assert "-m zabm download" in prepare, (
        "the installer must fetch or hash-verify the source pack before the "
        "pytest smoke check (issue #20)"
    )
    assert "pytest" not in prepare, "the source-pack step must not run the tests itself"
    assert smoke_checks.index("prepare_source_pack_for_tests") < smoke_checks.index("pytest"), (
        "run_smoke_checks must prepare the source pack before running pytest"
    )


def test_installer_reports_the_source_pack_step_in_its_plan() -> None:
    installer = INSTALLER_PATH.read_text(encoding="utf-8")
    plan = shell_function(installer, "print_plan")
    assert "source pack" in plan, (
        "the dry-run plan must disclose that the smoke tests need the source pack"
    )


def test_documented_quickstarts_state_the_source_pack_requirement() -> None:
    for path in (README_PATH, HANDOFF_PATH):
        text = path.read_text(encoding="utf-8")
        assert re.search(r"\bmake verify\b", text), f"{path.name} must document make verify"
        assert "pdf-doc" in text, (
            f"{path.name} must explain that make verify needs the downloaded source "
            "PDFs in pdf-doc/ (issue #20)"
        )
        assert re.search(r"\bdownload\b", text), (
            f"{path.name} must point to the download step or its automatic equivalent"
        )
    bootstrap = BOOTSTRAP_PATH.read_text(encoding="utf-8")
    assert "pdf-doc" in bootstrap, (
        "development-bootstrap-acceptance.md must state the pdf-doc/ prerequisite "
        "for its fresh-clone pytest run (issue #20)"
    )
    assert re.search(r"zabm download|fetches or hash-verifies", bootstrap), (
        "development-bootstrap-acceptance.md must name the fetch/verify step"
    )
