# Offline scaffolds and session checks implementation plan

**Goal** Reuse editable offline inputs and remove manual idle attestations.
**Spec** [Public interface](../../PUBLIC_API.md) and the approved first four templates.
**Architecture** Keep one CLI implementation in cst_automation, use installed
Python APIs and preserve the serialized session worker. Python 3.9+, pytest.

## Global constraints and review focus

Keep imports offline. Exercise existing destinations, stale evidence, coupled
states, active jobs and ambiguous native status. Preserve independent approvals.

- [x] Test and implement model templates with preview, parameter references and prepare_build.
- [x] Test and implement sweep planning and CSV analysis, including invalid axes and thresholds.
- [x] Test and implement shared init/list/describe, project recovery, brief discovery and CLI routing.
- [x] Test missing idle fields, explicit negatives, busy solver and remaining authorizations.
      Update session validation, native execution, handoff and recovery together.
- [x] Run offline pytest, build wheel and sdist, and inspect the staged diff for main.
