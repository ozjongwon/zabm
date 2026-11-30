# Single canonical dependency resolution: uv.lock

Date: 2026-11-30. Decided in issues #18 and #19.

## Decision

`uv.lock` is the only dependency-resolution source for development, test, and
evaluation environments. `scripts/install-dev.sh` (development profile) and
`.github/workflows/ci.yml` both run `uv sync --locked --all-groups` against the
same tracked `uv.lock`, so the installer and CI provably install identical
environments. The per-group requirement locks (`requirements/development.lock`,
`requirements/test.lock`, `requirements/evaluation.lock`) are removed; they
were frozen at bootstrap and drifted out of sync with `pyproject.toml`
(#18: a documented fresh bootstrap could not run pytest or pre-commit).

`requirements/runtime.lock` remains the hash-pinned install path for the
target-runtime installer (`--profile runtime` and `install-runtime.sh`). The
target-runtime acceptance posture requires explicit per-artifact hashes at
install time; `uv sync` verifies hashes stored in `uv.lock` but the runtime
profile must not resolve, so it keeps `uv pip install --require-hashes
--no-deps -r requirements/runtime.lock`.

## Consequences

- A dependency change updates `pyproject.toml` and runs `uv lock`; there is no
  second artifact to re-export.
- Drift cannot recur silently between the installer and CI because both read
  one file; `tests/test_dependency_locks.py` additionally pins the decision:
  it fails if the installer stops resolving from the canonical lock, if a
  removed requirement lock returns, if `requirements/runtime.lock` drifts from
  the exact `pyproject.toml` runtime pins, or if a pyproject dependency-group
  package is missing from `uv.lock`.
- `uv.lock` (machine-readable) replaces the hand-auditable per-group files as
  the review surface for version changes.
