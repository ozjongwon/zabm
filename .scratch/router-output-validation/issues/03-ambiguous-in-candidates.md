# 03: Evaluate "ambiguous" in candidate_intents semantics

**What to build:** Investigate how `candidate_intents` is consumed in `agent.py` and whether "ambiguous" should be added to the `EvidenceIntent` vocabulary, or if the model's use of "ambiguous" in candidates is actually correct semantic modeling.

**Acceptance criteria:**
- [ ] Review `agent.py` and other consumers of `candidate_intents` to understand the field's purpose
- [ ] Decide whether "ambiguous" belongs in `EvidenceIntent` Literal type or should remain excluded with proper prompt guidance
- [ ] If schema change is needed, update `EvidenceIntent` in `src/zabm/response.py` and propagate changes
- [ ] Run `make test` to confirm no regressions

**Blocked by:** Ticket 01 (prompt constraint) - need to verify the prompt fix works first before deciding on schema change
