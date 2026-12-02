# 02: Diagnosability - log pydantic validation errors

**What to build:** Add debug-level logging of pydantic ValidationError details before raising ProviderError, so --debug output includes field-level reasons for routing failures.

**Acceptance criteria:**
- [ ] Debug logger added in `src/zabm/routing.py` route method that logs `exc.errors()` before raising ProviderError
- [ ] Run `make test` to confirm no regressions  
- [ ] Verify that `./.venv/bin/python -m zabm ask "What are the steps for Test Function for Magura?" --debug` now outputs the validation error details

**Blocked by:** None (can start immediately)
