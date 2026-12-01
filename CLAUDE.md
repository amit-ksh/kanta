See AGENTS.md (same rules apply). Key rules:
- LLM never computes money; the rules engine does.
- Every outgoing message passes the guard.
- Money actions need human approval state.
- UI follows design/UI-RULES.md + design/theme.css.
- Hindi + English only. pnpm for JS, uv for Python.
- LLM access only through LLMClient (provider-agnostic).
