# Remove unused ingestion stage protocols

Date: 2026-12-01. Decided in issue #23.

## Decision

The six stage Protocols in `ingestion.py`
(`PageBlockClassificationStage`, `LayoutSpanStage`, `HeadingHierarchyStage`,
`ProcedureCandidateStage`, `CompletenessStage`, `EvidenceVerificationStage`)
are removed, together with the three result models that only they consumed
(`ProcedureCandidate`, `ProcedureCompletenessResult`,
`EvidenceVerificationResult`). Ingestion stage boundaries remain expressed by
the concrete stage classes `DeterministicPageBlockClassifier`
(`classification.py`) and `DeterministicHeadingReconstructor` (`headings.py`)
and by the stage result models that the pipeline actually passes around
(`PdfPageObservation`, `LayoutStageResult`, `PageBlockClassificationResult`,
`HeadingHierarchyResult`, and the procedure diagnostics in `procedures.py`).

## Context

`docs/maintainability.md` flagged the Protocols as "declared but not yet used
by a generic orchestration path" with two directions: adopt them behind a
generic staged runtime, or remove them if another design superseded them. A
repo-wide search found the Protocol classes referenced only at their
definitions, and the three orphan models referenced only by the Protocols.
Meanwhile the decomposition the Protocols were meant to enable had already
happened: classification and heading reconstruction live as concrete modules
with signatures matching the Protocols, invoked directly by `procedures.py`.
The Protocol layer was a design target that the implementation had bypassed,
not an active seam.

## Alternatives considered

- **Keep and adopt**: wire a generic staged runtime through the Protocols.
  Rejected: `procedures.py` already owns a concrete pipeline that works and is
  tested through the CLI seam; a generic stage runtime would add an
  indirection layer with a single production implementation, which is exactly
  the speculative generality the hotspot table warns against. Revisit only if
  a second parser family actually lands (ADR 0001 keeps the corpus bounded).
- **Keep as documentation**: rejected — the hotspot row explicitly listed
  "remove if another design supersedes them", and dead type surface gets
  type-checked but never exercised, which misleads readers about what the
  pipeline is.

## Consequences

- `ingestion.py` returns to its documented role: versioned ingestion contracts
  (profiles, layout/classification/heading result models, provenance). The
  stage-protocol paragraph in the dependency-direction section and the hotspot
  table row in `docs/maintainability.md` were updated in the same change.
- Pyright no longer checks six never-instantiated interfaces; the
  implementation classes are type-checked through real call sites instead.
- Future decomposition (e.g. pulling layout extraction out of `procedures.py`)
  should introduce stage interfaces only when a second implementation arrives,
  matching the maintainability guide's rule that depth comes from stable,
  small interfaces, not from speculative ones.
