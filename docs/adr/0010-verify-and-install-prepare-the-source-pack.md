# Verify and install prepare the source pack before tests

Date: 2026-11-30. Decided in issue #20.

## Decision

`make verify` and the development installer (`scripts/install-dev.sh`) both
prepare the gitignored `pdf-doc/` source pack before running the test suite.
They call `zabm download`, which is idempotent: a local PDF whose SHA-256
matches `data/manifests/source-pack-v1.json` is kept and only re-verified;
missing or hash-mismatched sources are fetched from the manifest URLs and
verified before they replace the local copy.

The evaluation-set tests validate every item's page locators against the real
page counts of the frozen PDFs (`src/zabm/evaluation_set.py`), so the source
pack is a test prerequisite, not an optional artifact. `pdf-doc/` stays
gitignored: it is rebuildable from the hash-pinned manifest, and committing six
manufacturer PDFs is not acceptable for this repository.

## Alternatives considered

- Document the prerequisite without enforcing it (the quickstart then fails on
  the next fresh clone exactly as it did in the first CI run and in CI fix
  f1ace8b's local counterpart).
- Skip the locator-validation tests when `pdf-doc/` is absent: hermetic, but the
  frozen-set validation silently stops running in the default gate.
- Cache `pdf-doc/` in CI keyed on the manifest hash: an optimization that does
  not change the local fresh-clone behavior.

Enforcement through an idempotent download keeps the full test coverage, makes
the documented quickstart self-contained, and costs no network traffic once the
pack is present.

## Consequences

- `make verify` runs `download` first (`verify: download health lint typecheck
  test`); with an intact pack the download step performs local hashing only.
  The guarantee assumes sequential make: with `make -j`, prerequisites run
  unordered, so the documented invocation is plain `make verify`.
- The development installer runs the same preparation before its pytest smoke
  check, with a documented fallback: if the fetch fails but hash-verifiable
  PDFs are already present in `pdf-doc/`, installation continues with a
  warning instead of failing closed on an air-gapped host.
- CI (`.github/workflows/ci.yml`) keeps its explicit `make download` step from
  f1ace8b; the Makefile prerequisite makes that step redundant but harmless.
- The decision is pinned by `tests/test_verify_pipeline.py`; drift in the
  Makefile, the installer, or the documented quickstarts fails pytest.
