# Issue #4: API–SKILL execution without MCP

Goal: remove the MCP protocol package without losing analysis, reports, owned-session operations or circuit-study provenance.

Architecture: skills select a scenario, offline discovery describes installed Python APIs, and Python / the existing owned-session CLI call the same services and worker. Public analysis and reporting live in `cst_automation`; transport-specific tools and schemas disappear.

Tech stack: Python >=3.9, setuptools, pytest, existing session worker and capability normalizers.

Spec: https://github.com/Ding-zhenke/cst-automation/issues/4

Global constraints: no native CST execution or existing simulation changes; work and tests stay in the isolated worktree / its parent audit directory. Never change global MCP configuration. Preserve saved-run, port-order, unit, ownership, request-id and recovery checks. Do not claim measured LLM token savings without actual measurements. User's latest instruction authorizes direct main integration after passing tests; no new branch or PR.

Review focus: extraction must preserve business behavior; offline lookup must not construct SDK/session objects; invalid input must fail before native side effects; unknown submission outcomes must not suggest rerunning with a new request ID.

## Tasks

- [x] Extract CSV analysis and reporting into `cst_automation.analysis` / `reporting`, with `AutomationError`, reusable file-analysis recipe, and migrated business regression tests.
- [x] Extend bounded offline discovery to module functions and scenario contracts derived from real signatures, and expose `python -m cst_automation api` / analysis CLI without native startup.
- [x] Migrate current skill / documentation entry points to API–SKILL, publish complete old-operation mapping, remove duplicated execution instructions and explain evidence boundaries.
- [x] Remove `cst_mcp`, its SDK extra, protocol-only tests and CI; migrate remaining meaningful service assertions. Keep worker/service business code.
- [x] Standardize actionable CLI errors using the existing shared error factory; retain stable old envelope fields and classify submission uncertainty conservatively.
- [x] Run offline regression tests, build package and plugin, verify fresh wheel without MCP SDK, and record reproducible scenario checks with honest metric limits.
- [x] Review the complete diff and fix material findings. Independent review cleared both P2 findings.

## Validation

Targeted tests first for new public contracts, then the full offline suite. Fresh-wheel smoke covers API lookup, CSV report, fake owned-session submit/status/resume and existing schematic export fixtures. Reject invalid inputs, stale/unsupported workers, wrong saved runs and duplicate/uncertain submission paths using existing service tests plus targeted additions. Compare removal footprint and scenario outputs; model token totals remain unavailable unless collected by a real harness.

Publication: commit and push main after validation under the user’s latest instruction; remote integration evidence is recorded separately in work/20261201_remove_mcp/github-final.json.
