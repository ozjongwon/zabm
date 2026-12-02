# 01: Prompt constraint for candidate_intents

**What to build:** Add explicit constraint to the system prompt that `candidate_intents` must be a subset of `[specification, compatibility, procedure, out_of_scope]`, preventing models from including "ambiguous" (which is valid as an `intent` but not as a `candidate_intent`).

**Acceptance criteria:**
- [ ] System prompt in `src/zabm/routing.py` includes the line: `candidate_intents must be a subset of [specification, compatibility, procedure, out_of_scope]`
- [ ] Run `make test` to confirm no regressions
- [ ] Verify that the original failing case (`candidate_intents: ["procedure", "specification", "ambiguous"]`) now produces a valid route instead of a ValidationError

**Blocked by:** None (can start immediately)
