"""Structural validation of the dependency-resolution decision per issue #19.

uv.lock is the single canonical resolution source. CI installs with
``uv sync --locked --all-groups`` and the development installer performs the
same sync against the same lock, so the two documented paths cannot diverge.
requirements/runtime.lock stays canonical for the target-runtime installer,
whose security posture requires explicit per-artifact hashes at install time.
These tests pin that decision so the removed per-group requirement locks
(development/test/evaluation) cannot silently return, and so the surviving
runtime lock cannot drift from the exact pyproject runtime pins.
"""

from __future__ import annotations

import re
import tomllib
from pathlib import Path
from typing import Any, cast

import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]
INSTALLER_PATH = REPO_ROOT / "scripts" / "install-dev.sh"
UV_LOCK_PATH = REPO_ROOT / "uv.lock"
RUNTIME_LOCK_PATH = REPO_ROOT / "requirements" / "runtime.lock"
REMOVED_LOCKS = (
    "development.lock",
    "test.lock",
    "evaluation.lock",
)


def read_installer() -> str:
    if not INSTALLER_PATH.exists():
        pytest.fail("scripts/install-dev.sh is missing")
    return INSTALLER_PATH.read_text(encoding="utf-8")


def load_pyproject() -> dict[str, Any]:
    with (REPO_ROOT / "pyproject.toml").open("rb") as handle:
        return tomllib.load(handle)


def normalize_name(raw: str) -> str:
    """Normalize a Python package name the way installers compare them."""
    return re.sub(r"[-_.]+", "-", raw).lower()


def uv_lock_versions() -> dict[str, str]:
    """Map normalized package name -> resolved version for every uv.lock package."""
    with UV_LOCK_PATH.open("rb") as handle:
        lock = tomllib.load(handle)
    entries = cast("list[Any]", lock.get("package", []))
    versions: dict[str, str] = {}
    for package in entries:
        record = cast(dict[str, Any], package)
        versions[normalize_name(str(record.get("name", "")))] = str(record.get("version", ""))
    return versions


def runtime_lock_entries() -> list[str]:
    """Return each requirements-runtime entry as one logical line (continuations joined).

    requirements files escape newlines with a trailing backslash; a pin and its
    hashes therefore span several physical lines.
    """
    logical: list[str] = []
    pending = ""
    for raw in RUNTIME_LOCK_PATH.read_text(encoding="utf-8").splitlines():
        stripped = raw.split("#", 1)[0].rstrip()
        if stripped.endswith("\\"):
            pending += stripped[:-1].rstrip() + " "
            continue
        entry = (pending + stripped).strip()
        pending = ""
        if entry:
            logical.append(entry)
    return logical


def runtime_lock_pins() -> dict[str, str]:
    """Map normalized name -> exact pin from requirements/runtime.lock."""
    pins: dict[str, str] = {}
    for entry in runtime_lock_entries():
        match = re.match(r"([A-Za-z0-9][A-Za-z0-9._-]*)==([^ \\]+)", entry)
        if match is not None:
            pins[normalize_name(match.group(1))] = match.group(2).strip()
    return pins


def installer_uses_locked_sync(installer: str) -> bool:
    return "uv sync --locked" in installer


def installer_covers_all_groups(installer: str) -> bool:
    return "--all-groups" in installer


def test_installer_installs_from_the_canonical_uv_lock() -> None:
    installer = read_installer()
    assert installer_uses_locked_sync(installer), (
        "install-dev.sh must resolve dependencies with 'uv sync --locked' from "
        "the canonical uv.lock (issue #19 Option B), not from requirement files"
    )
    assert installer_covers_all_groups(installer), (
        "the development profile must install every dependency group exactly as "
        "CI does ('--all-groups')"
    )


def test_installer_no_longer_installs_from_removed_requirement_locks() -> None:
    installer = read_installer()
    for removed in REMOVED_LOCKS:
        assert removed not in installer, (
            f"install-dev.sh still references {removed}; the per-group "
            "requirement locks were removed by issue #19 Option B"
        )


def test_removed_requirement_locks_do_not_exist() -> None:
    for removed in REMOVED_LOCKS:
        path = REPO_ROOT / "requirements" / removed
        assert not path.exists(), (
            f"{path.relative_to(REPO_ROOT)} was removed by issue #19 Option B; "
            "uv.lock is the single canonical resolution source"
        )


def test_runtime_lock_still_exists_for_the_target_runtime_installer() -> None:
    assert RUNTIME_LOCK_PATH.exists(), (
        "requirements/runtime.lock is the hash-pinned install path for the "
        "target-runtime installer and must stay tracked"
    )


def test_every_runtime_pin_is_hashed() -> None:
    for entry in runtime_lock_entries():
        assert "--hash=" in entry, (
            f"unhashed pin in requirements/runtime.lock: {entry.split(' ', 1)[0]}"
        )


def test_runtime_lock_matches_the_exact_pyproject_runtime_pins() -> None:
    project = cast(dict[str, Any], load_pyproject()["project"])
    direct: dict[str, str] = {}
    for entry in cast("list[Any]", project.get("dependencies", [])):
        text = str(entry)
        match = re.fullmatch(r"([A-Za-z0-9][A-Za-z0-9._-]*)\s*==\s*([^;]+)", text)
        assert match is not None, f"runtime dependency is not an exact pin: {text}"
        direct[normalize_name(match.group(1))] = match.group(2).strip()

    pins = runtime_lock_pins()
    for name, version in direct.items():
        assert pins.get(name) == version, (
            f"requirements/runtime.lock pin for {name} is "
            f"{pins.get(name)!r} but pyproject pins {version!r}"
        )


def test_dev_group_tools_appear_at_the_locked_versions_in_uv_lock() -> None:
    """The pre-agreed drift check from issue #18, applied to the surviving source.

    pyproject gains pre-commit and pytest-xdist; the removed locks went stale.
    This asserts the canonical lock actually resolves the pyproject groups so
    the #18 failure mode (a lock that silently misses a pyproject package)
    cannot recur in uv.lock itself.
    """
    groups = cast(dict[str, Any], load_pyproject().get("dependency-groups", {}))
    locked_versions = uv_lock_versions()
    for group, entries in groups.items():
        for entry in cast("list[Any]", entries):
            match = re.fullmatch(
                r"([A-Za-z0-9][A-Za-z0-9._-]*)",
                str(entry).split("==")[0].split(">=")[0].split("[")[0].strip(),
            )
            assert match is not None, f"unparsable requirement: {entry}"
            name = normalize_name(match.group(1))
            assert name in locked_versions, (
                f"dependency-groups.{group} package {name} is missing from "
                "uv.lock; run 'uv lock' after changing pyproject"
            )
            if "==" in str(entry):
                expected = str(entry).split("==", 1)[1].split(";")[0].strip()
                resolved = locked_versions.get(name)
                assert resolved == expected, (
                    f"dependency-groups.{group} pins {name}=={expected} but "
                    f"uv.lock resolves {resolved!r}"
                )


def test_pyright_nodejs_extra_dependencies_are_resolved_in_uv_lock() -> None:
    """pyright[nodejs] pulls nodeenv + nodejs-wheel-binaries; both must resolve."""
    locked_versions = uv_lock_versions()
    for transitive in ("nodeenv", "nodejs-wheel-binaries"):
        assert transitive in locked_versions, (
            f"pyright[nodejs] transitive dependency {transitive} is missing from uv.lock"
        )
