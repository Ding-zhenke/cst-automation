# cst-automation 与领域包的公共接口

## ADS batch exchange

`prepare(plan, run, *, local_queue=None)` writes the same v1 packets and
returns the batch record without network operations. A local queue override
keeps transport-specific resource settings out of the solver packets.
The optional [UU controller](../skills/keysight-ads-simulation/references/uu-batch.md)
uses this entry and the existing compute and collection APIs.

`cst_automation.ads_batch` provides `dispatch(plan, run)`, `publish(run)` and
`collect(run, *, wait=0)`. These offline functions accept filesystem paths and return
JSON-compatible reports. `execute(queue, resource, batch, sha256, scratch, runner)`
is the compute-side adapter for one explicitly selected request. The ADS skill
supplies the runner on the licensed machine. See the [v1 exchange format and
commands](../skills/keysight-ads-simulation/references/batch.md). Each resource
receives an independent request and returns a verified per-case inventory.
No CST session or background network service is involved.

## Antenna Magus reference lookup

`cst_automation.magus.lookup_magus(query='', *, database=None, reference=None,
component_id=None, frequency_ghz=None, band_ghz=None, fixed_mm=None, output_dir=None,
library='auto')` and `cst magus` search installed examples and the Professional
design sketch catalog. Use `library='professional'` or `'examples'` to restrict
the source. Explicit database, numeric ID and local reference inputs stay scoped
to their original sources. Professional rows use `match='catalog'`, a stable
`catalog_key`, null numeric ID and scale, and empty parameters. The report
counts reference and catalog rows separately because designs can overlap.
See [schema, frequency matching and examples](guides/antenna-magus.md).
Results include source identifiers, frequency anchors in GHz, match status,
linear scale, per-parameter source and candidate values, units and warnings.
Only a requested fresh output directory receives local sketches, JSON and HTML.
No CST SDK, project writes, synthesis or solve. This adds no session operation.

## 0.4.11 — Transient Qt window during a saved SAT import

Workers advertising `sat-transient-review-v1` can verify a returned single
`import_sat` in an owned background modeling plan before publishing its
receipt. A successful recovery records `completion_evidence.import_review`,
the original monitor evidence and a bounded read of the existing open tab.
It requires a complete preceding inspection, an exact saved checkpoint,
unchanged identities and reviewed input, and a matching native solid delta.
The normal subsequent inspect remains the dependency for the next stage.
This adds no public mutation or general fence override. Previously stopped
jobs retain their original status.

`retire_closed_working_project` also accepts the last native tab's successful
`close_project(release_if_empty=True)` with an identified, verified DE exit
and no registered environment. Retirement itself remains metadata-only.

## 0.4.7 — 同拓扑多参数工况共用一个 MWS 工程

同拓扑、多取值的独立 EM 工况默认采用 CST Parameter Sweep。先单独提交
`configure_sweep`，审阅全部启用序列、角点、配置回执及保存状态。获准运行后，
在原会话提交 `solve`，传同一个 `project_id` 和 `sweep_config_job_id`（最后一次
成功配置的 job ID）。省略 mode 时自动选择 `native_parameter_sweep`，显式指定
其他模式会被拒绝。提交和执行时均校验配置任务、工程、保存摘要及磁盘文件。
配置回执用于识别保存基线，CST 启动时执行所有启用的序列。配置的历史标题包含内容摘要。

兼容已有已审阅的原生配置，允许显式 `mode="native_parameter_sweep"`。
执行要求所属 worker 有 `native-em-parameter-sweep-v1`，按配置回执启动还要求
`sweep-config-job-v1`。受保护工作流保留逐点检查。仅配置不会运行，普通
`solve` 仍是单次 EM。按原任务 ID 恢复，在保存结果中核实正 Run ID、实际参数组合及完整频轴。

`setup.run_parameter_sweep()` 在 model3d 上执行一次 ParameterSweep.StartActiveSolver
和 Start，启动命令留在可重建的历史之外。`run_parameter_sweep_checked(...)` 复用
RunContract。会话负责保存和消息检查。逐点完整性与收敛另查原生日志和结果。

## 0.4.6 — 离线脚手架与所属会话空闲检查

`cst init KIND [DIR] [--template NAME]` 初始化 model、sweep、analysis、project。
`cst scaffold list` 和 `cst scaffold describe KIND` 可离线查询，以上命令也支持
`python -m cst_automation`。初始化只写新目录。用 `api QUERY --brief` 查询精简签名。
建模计划仍需独立审阅后提交，模板不启动 worker 或求解器。

所属会话的 `confirm_idle` 改为可省略的兼容字段。程序按操作核查队列、未决写入、
进程及可用的原生求解状态。显式报告非空闲仍阻止操作。不能将调用者的布尔值或
单个 EM getter 记录为完整 DS 空闲证明。保存基线、丢弃、关闭、运行授权仍分别检查。
直接使用非会话底层接口时以该接口的签名为准。

## 0.4.1 — Diagnose and revise after a failure

`start_build` adds optional keyword arguments `source` (absolute Python file)
and `generator` (function name). Supply both for a source-linked build.
Start with one plan. `task_status` exposes `repair_context` after a confirmed
discard, including the failed job, call, diagnostics and static source hints.
`resume_task(..., repair=plan, repair_for=job_id, repair_note=explanation)`
binds the new plan to that failure. For linked tasks, edit the same source
first and supply both fields. Source is indexed without execution. The agent
edits and regenerates the plan outside the worker. Dynamic revisions have no
fixed count. An unchanged plan or a stalled retry without fresh analysis is
rejected. Legacy unlinked builds still accept up to three initial alternatives.
CLI equivalents are `--source`, `--generator`, `--repair-for`, `--repair-note`
and `--follow` on build/resume to wait for the next decision.

## 0.4.0 — Durable modeling tasks

`tpc_service.sessions.tasks` exposes `start_build(manager, session_id, credential, task_id, plan, *, reviewed_digest, recover_draft=False, repairs=(), working_path=None)`,
`task_status`, `resume_task`, `stop_task`, and `clean_task`. Each control takes
`(manager, session_id, credential, task_id)`. The task ID is also the initial
draft ID. The `cst` command exposes build, status, watch, resume, stop and clean.
Use a private session reference and a prepared JSON plan. Stop is cooperative
at stage boundaries. Follow already submitted jobs by their stable request IDs.
Only reviewed corrected plans may replace a confirmed failed disposable draft.
Cleanup is scoped to owned task projects. No solve is part of this build route.

## Owned build plans, recovery and circuit handoff

- `setup.create_polygon_sheet(points, name, *, z=0, curve="curve1", component="component1", material="PEC")`,
  `create_polygon_prism(points, name, thickness, *, ...)` and
  `cut_polygon(target, points, name, thickness, *, ...)` compose the existing
  polygon, cover/extrude, translation and subtraction APIs. Use local names
  and an existing curve group. Cutters use the target component. These
  methods accept explicit numbers and expressions in the current WCS.
  Free port ranges quote symbolic expressions by default. Explicit
  `parameterized_ranges=False` selects legacy VBA.
- `cst_automation.model_plan.prepare_build` checks ordered stages, declared
  parameters, reviewed fixed inputs and the preview file offline. The returned
  digest binds the preview bytes and executable plan. Approval comes from the
  caller after design review. `tpc_service.sessions.build_runner.run_build`
  uses the existing owned manager to create a fresh MWS draft, execute each
  approved batch and check declared native observations before advancing.
  No solver is started. Recovery uses a corrected plan and a new project ID
  in the same session after confirmed draft discard.
- `tpc_service.sessions.build_recovery.wait_build_job(manager, session_id,
  credential, job_id, *, timeout=600, recover_draft=False)` follows one job.
  Its returned copy includes `recovery.action` and `recovery.discarded`.
  Opt in only for a disposable, task-owned new build. A confirmed single-OK
  History Error may be acknowledged once. The original failure stays recorded.
- `close_project` optionally takes `release_if_empty=true` with capability
  `empty-de-release-v1`. Check `environment_closed` and `release_reason`.
  Ordinary tab close preserves the DE. Full session close checks process exit
  and skips closed tabs. Empty DE release keeps the session reusable.
- `cst_automation.cosimulation.review_handoff(route, source, target, *, manifest_path=None)` checks the selected native CST
  or ADS route against supplied project, run, port and frequency evidence
  offline. Use `cst` for a same-project handoff or `ads` for a file-backed
  handoff. It does not configure a task, launch software or certify a solve.

## Parameterized model inputs

New designs define `fmin` and `fmax` in project frequency units, then use
`set_frequency_range("fmin", "fmax")`. Define independent dimensions with
`para` and pass names or derived expressions to geometry and port methods.
Explicit numeric arguments retain their fixed meaning.

`cst_automation.parameterization.review_parameterization(calls, parameters=None)`
reviews a list of model API calls offline. Supply the names of parameters already
defined to also check references. Earlier `para` calls extend that list.
It returns findings with zero-based `call_index`, `method`, indexed `field`,
`value` and `reason`. It checks both model band endpoints, common primitives,
profiles, extrusions, transforms and coordinate ports. Literal geometric zeros
are skipped. Constant expressions, unparsed expressions and unquoted symbolic
free-port ranges merit review. Only explicit inputs on covered methods are checked.
Codex uses this check in `prepare_build`. Direct Python and ordinary session
calls accept fixed values without policy warnings. This checks
submitted expressions only. Check native rebuild and linkage separately.

## Owned 3D building and failed drafts

Workers advertising `model-build-v1` scope the DE's `quiet_mode_enabled()` to
3D modeling and validation when available. Successful 3D `history` and
non-settings `model_api` stages call `setup.reset_view()` before saving.
`view_reset` reports the call outcome separately from geometry validation.
After reopening for delivery, `reset_view` with just `project_id` activates the
owned open tab and fits the camera without saving, rebuilding or adding history.
The view receipt separates camera fit, `Plot.DrawBox(True)` and the Windows
Axes checkbox readback. Only an identified, unchecked Axes control in the
owned project window may be toggled. Unavailable readback remains explicit.
Both Python factories and `model_api` emit `.Colour` before `.Create` in the
same material block for custom, tensor and gyrotropic materials. Omitted
colors use a name-based palette. Explicit `color` and `colour` take precedence.
The saved project record tracks submitted `material_colors` as RGB hex strings.
Low-level material factory signatures and caller-supplied physics are unchanged.
The original failed job, its messages and the last saved baseline remain available.

For a disposable MWS created with `create_project` by this worker, submit
`discard_failed_build` with `project_id`, `failed_job_id`, `expected_digest`,
`confirm_discard=true` and a bounded `review_note` covering
the failed draft and absence of unrelated edits. This operation requires the
current returned build error, matching original worker, DE and open project,
unchanged saved file and an otherwise idle queue. It calls native `Project.close()`
without saving, verifies the surviving tabs and digest, and retires that ID.
Only a verified success releases this failure. The receipt reports `saved=false`,
`tab_closed=true`, `retired=true`, `environment_closed=false`, `files_deleted=false`.
Correct the Python generator and explicitly submit `create_project` with a new
ID, unused destination and fresh request/stage IDs on the same session.
Ordinary `close_project` retains its save-first contract.

## Saved CST and ADS engineering evidence

- `cst_automation.isolator_bands.analyze_isolator_band` and `rank_candidates` accept directed carrier measurements, RF sweep grids, an anchor and joint limits. Band edges are sampled endpoints. Ranking can use bandwidth, mean or maximum insertion loss. This compatibility API belongs to the Python runtime and is distributed separately from the skills.
- `cst_automation.sparameter_mirror.generate_mirror_vba` generates a settings block for a reviewed reciprocal single-mode map. `verify_saved_mirror` verifies the effective saved configuration against that map. [Input and command examples](../skills/cst-simulation/references/sparameter-mirror.md).
- `cst_automation.sparameter_mirror.plan_mirror_excitations(spec)` or `python -m cst_automation.sparameter_mirror plan mirror.json` estimates full-matrix excitation coverage for the same reviewed map. Optional `required_excitations` lists ports whose independent fields are needed. The plan preserves these sources, reports candidate representatives and their mirror partners, and counts possible savings. It neither configures the source list nor verifies an actual run. The VBA generator only sets symmetry groups. Check field-source requirements separately in CST. [T-solver planning](../skills/cst-t-solver-settings/SKILL.md).
- `cst_automation.carrier_field.export_field_basis` exports identified leaves through an already owned CST app. `setup.export_complex_field_ascii(..., grid=...)` supports native fixed-number subvolume sampling. `reconstruct_field` consumes a saved basis and direction-specific incident waves to write a complex field NPZ and provenance. [Field reconstruction](../skills/cst-circuit/references/fixed-carrier-field.md).
- Project-owned workflow comparisons read named evidence selectors from both netlists, native geometry/port readbacks and SNP files. JSON and Markdown previews share the same parsed connection records. [Executable candidate comparison](../skills/cst-sessions/references/candidate-comparison.md).

## API–SKILL contract after MCP removal (Issue #4)

The maintained execution path is SKILL → offline Python API discovery → public
Python APIs / owned-session CLI → the existing service and worker. `cst_mcp` and
the `mcp` package extra are intentionally removed; no compatibility server is
installed. Ownership, request identity, workflow gates and worker capabilities
remain enforced by `tpc_service`, not by a transport wrapper.

CSV analysis and report APIs move to `cst_automation.analysis` and
`cst_automation.reporting`; reusable file workflows use `cst_automation.recipes`.
`cst_automation.errors.AutomationError` reuses the existing `structured_error`
factory and its `code/message/details/retryable` envelope. Action context belongs
in details (`stage`, `submission_state`, `next_step`); an unknown dispatch outcome
requires inspection of the original request/job, never automatic resubmission.

`cst_automation.discovery.describe_api` stays bounded and offline. It describes
installed signatures and explicit scenario metadata; it cannot certify the
capabilities of an already running worker. `python -m cst_automation api` exposes
the same lookup. Large results and reports are returned by artifact path, while
task status and summaries remain compact. See the migration guide for replaced
MCP operations and the validation record for evidence limits.

`SessionManager.request_status(session_id, credential, request_id)` and CLI
`request --request-id ORIGINAL` inspect the original durable receipt without
starting a worker. `not_found` is an observation, not proof that a concurrent
submission cannot still publish. Submit errors distinguish validation/preflight
rejection, unknown persistence, and a persisted submission whose dispatch failed.

`RunService.result(job_id, *, require_success=True)` now carries the former MCP
result gate in the service itself. Non-successful jobs raise `ServiceError` with
their original error and job identity. Explicit `require_success=False` returns
diagnostic/partial summaries only; raw `get(job_id)` remains available for status.

## Read-only visible window snapshots

`cst_solver.window_capture.list_windows(*, pid, expected_creation_time)` lists
top-level windows of one identified process using Win32 metadata, without a UIA
control tree. `capture_window(output_path, *, pid, expected_creation_time, hwnd,
max_size=1600, crop=None)` captures the visible screen rectangle of one explicitly
selected window and writes a new PNG plus a JSON receipt. Process identity uses
the exact decimal FILETIME string returned by `cst_solver.host.process_identity`,
not Unix seconds. Identity and window bounds are checked before and after capture.

The optional `screenshot` extra supplies Pillow. The longest image edge defaults
to 1600 pixels; `max_size=0` retains native resolution. `crop=(left, top, right,
bottom)` selects physical pixels relative to the window rectangle before scaling.
The receipt records identity, screen bounds, clipping, output dimensions and hash.
Existing output files are not overwritten. Hidden/minimized/DWM-cloaked windows,
regions outside the virtual desktop bounding rectangle,
inaccessible desktops and changed identities fail without foregrounding, restoring
or moving a window. Overlap from other windows may appear in the image: occlusion
is unknown, and process identity is not proof of pixel provenance.
Gaps between physical monitors inside the virtual desktop rectangle are not
verified; the receipt explicitly reports this limit.

CLI: `python -m cst_solver.window_capture list --pid PID
--expected-creation-time FILETIME`; `capture` additionally requires `--hwnd HWND
--output ABS.png`, with optional `--max-size N` and `--crop L T R B`.
Only compact JSON and file paths are returned, never image base64 or a UIA tree.
There is no CST SDK call, attach, worker upgrade, quiet-mode change, mouse/keyboard
operation or solver submission. This module is not a session operation. Visual evidence cannot certify hidden settings, numerical results, idle
state or failure recovery. See [window snapshots](guides/window-snapshots.md).

## Schematic S-parameter study exports

`CircuitResult(project_path).export_touchstone(destination, *, matrix_paths,
port_order, reference_ohm, frequency_unit, run_id, expected_parameters=None)`
exports one saved schematic matrix to a new `.sNp` and JSON sidecar.
`CircuitResult.export_touchstone_sweep(output_dir, *, matrix_paths, port_order,
reference_ohm, frequency_unit, run_ids=None, parameter_names=None,
expected_parameters=None)` exports saved positive native runs to a new directory.
`matrix_paths` is the complete square matrix of actual discovered schematic tree
paths, with response rows and excitation columns in explicit `port_order`; no
tree paths, two-port limitation, internal loading-port selection or mode count
are inferred. The caller selects the intended loaded circuit task's external
network matrix, not the unconnected 3D matrix. Every path must contain each
selected positive integer run. With `run_ids=None` all paths must have identical
positive run sets; incomplete coverage is refused rather than intersected.

All native stored parameters are retained. `parameter_names` asserts required
geometry/device-state keys without dropping other keys. Single-run
`expected_parameters` is an optional expected parameter subset; for a sweep it
maps every selected integer (or decimal-string) run key to its expected subset.
Stored values must match exactly. Missing paths/runs/parameters, native result ID
mismatches, non-finite or non-increasing data, differing axes, and incompatible
units fail; neither method falls back to Current Run 0 or a previous run.
`frequency_unit` must match the saved frequency axis and S values must be
dimensionless complex samples. The required `reference_ohm` is a common positive
real native S-wave reference, never a default or renormalization request.
Available native references must agree; if the SDK cannot expose them the
metadata labels the impedance as a caller assertion. Complex or differing
available native references are rejected rather than written as scalar data.

Output metadata records `source_kind="native_saved_run"`, `domain="schematic"`,
project, ordered ports, all matrix paths, normalization evidence, native run and
parameter identities, curve digests and output SHA-256. Sweep data is validated
before staged publication. Existing files/directories are refused. Native run
IDs may be reused; exported parameter matches do not prove matching geometry,
dependencies, new execution, convergence or future native persistence.
`solver_verified` and `execution_identity_verified` remain False. The shared
Touchstone writer preserves full complex RI matrices and format-specific order.

`StudyResult(batch_path).export_touchstone_sweep(output_dir, *, matrix_results,
port_order, reference_ohm, frequency_unit, case_ids=None)` exports a full square
matrix of explicitly named archived schematic results for each selected case.
With no selection it requires a successful, complete study; an explicit subset
may select only successful cases from a partial study. Every case digest, matrix
entry, source unit, frequency grid and common task is checked before any output
is created. Case IDs, all geometry/device parameters, source tree paths, source
run IDs and archive digests accompany the `.sNp` files in `manifest.json`.
Case identities and parameters must match their study plan/manifest; each matrix
comes from one recorded source Run ID within the selected schematic task. The
manifest retains parameter definitions including units and scope. Incomplete
exports are never published to the final destination, including write failures.
Run 0 in these records denotes the historical snapshot source and is never read
again from CST. The caller must confirm that the S data already uses the stated
common positive real reference impedance: export does not renormalize modes.
The destination must not exist. This API is offline and does not execute a study
or claim loaded-field reconstruction or native convergence.

Use the relevant skill to select these Python APIs or the owning CLI workflow.
Service routes must be registered explicitly and cannot be assumed from Python
source presence. Query installed signatures, then verify the owning worker capability.

## Offline API discovery

`cst_automation.discovery.describe_api(query, *, limit=10)` searches public
methods on installed `setup`, `Result`, `CircuitAPI`, `CircuitResult`, `StudyResult`,
`RunService`, `SessionManager` and registered module functions. Queries accept
qualified names, fragments and curated scenario aliases such as `CSV report`,
`owned session`, `port loading`, `circuit study` and `S export`. `limit` is 1–25.
The result retains query/coverage/matches/total_matches/truncated/evidence/guide,
adds module_coverage/scenarios/total_scenarios/scenarios_truncated, and provides
actual signatures, public import paths, defining paths and the installed
`model_api` whitelist flag. Entry metadata identifies units, minimum examples,
preconditions, outputs, evidence level, action class, worker requirements,
common errors and semantic validation entrypoints; uncurated metadata is unknown.

`python -m cst_automation api QUERY [--limit N]` exposes the same lookup.
Discovery never instantiates these classes, loads the CST SDK, starts a worker
or creates a work directory. An empty match list is not proof the entire library
lacks a capability. Installed source does not certify an existing worker or
native validation. See [API discovery](guides/api-discovery.md); submission
requirements remain in the selected skill and operation contract.

## Standalone schematic Python template

`cst_automation.templates.write_schematic_sp_audit_template(destination, *, settings)`
generates a self-contained `.py` or `.rtpy`, refusing an existing file. Settings
are `output_directory` (absolute), `task_name`, `port_order`, complete square
`matrix_tree_paths` and actual `frequency_unit`. This is SDK-free preparation:
no import into CST, registration, callback or solve is performed. The template
uses only stdlib and CST's own `cst.tbpp`, reads the framework's exact positive
schematic result ID, and writes a content-addressed full complex matrix audit.
It never substitutes current run 0. Parameter association, reference impedance,
source freshness and geometry update are explicitly unverified. Standard
Touchstone export remains the built-in template or saved-result API. See
[configuration and first binding](../skills/cst-result-templates/references/schematic-sp-audit.md).

## Expose self-EM reference pins

Python:

```python
pins = app.circuit.list_pins(block_name)
report = app.circuit.expose_em_port_references(
    block_name,
    expected_pins=[pin['pin_name'] for pin in pins],
    allow_layout_reset=True,
)
```

签名：`CircuitAPI.expose_em_port_references(block_name, *, expected_pins, allow_layout_reset=False)`。

配置真实同工程self-EM块的Port References，仅使用官方Block对象的`GetDifferentialPorts`、`SetDifferentialPorts(True)`、`GetNumberOfNonReferencePorts`、`GetNumberOfPorts/GetNumberOfPins`及`IsPinConnected`。这些getter/命令依据本机CST 2026 Help `mergedProjects/VBA_DES/special_vbacommands/blockobject.htm`。不创建块、不接线、不启动任务、不保存；所属会话build路由会保存。

`expected_pins` 为调用前原生 `pin_name` 的完整有序列表，拒绝缺失、重复和变化。目标须唯一、类型是self-MWS、文件来源是当前已保存工程的绝对路径。首次启用要求目标所有原生pin均未连接，且完整net列表中也不存在该块。原生命令立即生效并重置自定义引脚名和布局，因此需要显式 `allow_layout_reset=True`。该开关是调用参数，不要求新增用户确认；可在当前已授权配置范围内提供。若已启用，则不再次调用setter，允许只读核验已有连接。

读回必须确认differential=True、有可见参考口、非参考口数保持、全部nets不变。首次启用后目标仍应无连接。返回 `changed`、`before/after`（原生pins/counts/连接状态/nets/source_project）、`pin_layout_reset`、`reference_pins_exposed`、`native_pin_readback_verified=True`。`em_port_mapping_verified`、`saved_reopen_verified`、`solver_verified`始终False；新增参考引脚不是新增EM物理模式。用户后续使用返回的实际引脚名接线，仍须独立核对3D模式、极性及参考面。

写前拒绝为 `circuit_topology_invalid`；setter尝试后错误为 `circuit_build_partial`，保留before、attempted和stage，不回滚、不重试。静态参数错误为ValueError。服务把部分写入证据保存到已有circuit_failures路径。

所属会话提交：

```python
manager.submit(session_id, credential, request_id, 'circuit', {
    'project_id': project_id,
    'kind': 'build',
    'settings': {
        'operation': 'expose_em_port_references',
        'block_name': block_name,
        'expected_pins': current_ordered_pin_names,
        'allow_layout_reset': True,
    },
})
```

需worker capability `circuit-em-port-references-v1`；提交时拒绝旧live worker，执行前再次核对。独立非borrowed RunService不允许该原生变更。沿用当前所属会话 CLI 或 `SessionManager.submit`，不创建旁路连接。

## Owned fixed-topology study admission

`CircuitAPI.run_parameter_study` 后端、spec schema和结果验收逻辑不在此改动中放宽。新增所属会话准入使现有显式逐点接口可以沿当前app执行：

```python
manager.submit(session_id, credential, request_id, 'circuit', {
    'project_id': project_id,
    'kind': 'study',
    'settings': {'operation': 'run_parameter_study', 'spec': study_spec},
})
```

只允许未绑定其他受保护workflow、无任何遗留 `.workflow.json` marker、已保存且仍开放的注册工程。会话须ready、没有uncertain/launch_intent/其他在途job。settings只含operation/spec和可选workflow='circuit'；spec必须通过 `normalize_parameter_study`，全部执行源明确run_id=0。拓扑/叶任务/单self-EM/原生参数和结果新鲜度仍在后端独立验证。

队列job的 `workflow_guard` 固定 `kind='circuit-parameter-study-v1'`、spec_digest、project_path和saved_digest。执行前重核；规格或已保存输入改变则 `workflow_stale_request`，磁盘与注册摘要冲突则 `workflow_project_changed`。worker声明 `circuit-parameter-study-v1`，提交时拒绝旧live worker且不强行重启，dispatch再次检查；没有worker时可正常由会话启动兼容worker。

已有bound schema v1参数→EM→HB及schema v2 EM-only继续拒绝该study，以免绕开既有证据链。旧parameter_sequence、未知settings、不完整输入、历史run代替当前执行源均不通过。工程归属、formal path和BorrowedApp路由沿原有session实现，没有新连接入口。

默认 Python/所属会话 CLI；同一 `SessionManager.submit` 操作保留工作流校验。独立 `RunService` 的 `study/run_parameter_study` handler 不是所属会话接口，不能用它接管已绑定工程。

## Session model API: solver and import settings

The explicit session `model_api` whitelist also includes `create_floquet_port`.
Its Python API and the entire session batch share the same offline command
validation: Zmin/Zmax selector, positive integer mode count, empty label/folder,
and a finite numeric or syntactically valid CST reference-plane expression.
Validation occurs before the first batch mutation; it does not establish that
the required unit-cell boundaries exist or that the native Floquet settings were
read back. The operation configures only the selected face without resetting
the other face or starting a solver.

The bounded `model_api` session operation accepts `configure_fem_solver` with
`sweep_method` set to `General purpose` or `Discrete samples only`. A call batch
containing only solver-setting methods is recorded and saved without rebuilding
or solving. Discrete FEM sweeps require a worker advertising
`fem-discrete-sweep-v1`; settings-only FEM calls require
`fem-settings-no-rebuild-v1`. Older workers are rejected before enqueue or
project access.

The same operation exposes typed time-domain controls and `import_sat` for
existing absolute `.sat` or `.sab` files located beside the registered project.
The SAT `tpn` material option accepts Python `True`/`False` and the legacy
strings `"True"`/`"False"` consistently in both the public API and session
preflight; integers such as `0`/`1` are not boolean options.
Time-domain controls require `td-em-settings-v1`; `set_mesh_auto` also requires
`td-mesh-minimum-step-v1`; SAT imports require `sat-import-v1`. Calls validate
their arguments and compatible worker capability before project mutation. These
capability checks describe software compatibility only; they do not certify
native CST readback or solver results.

`native-static-sp-v3` 在 v2 串联源控制链之外，支持显式 `resistor_to_ground` 控制链：审阅指定宿主端口、双端电阻、接地块和各端口索引，检查原生完整网表、电阻单位及 50 Ω 阻值，不添加 DC 或泵源。该能力需要兼容的所属 worker；本轮仅离线验证，不代表七管实机 SP 已运行。


## 同工程宿主零偏静态 SP 会话操作

`prepare_native_static_sp`、`review_native_static_sp`、`run_native_static_sp`、`read_native_static_sp` 使用已经保存且空闲的所属工程及 `native-static-sp-v3` worker，不启动 worker、不删除宿主块。准备与审阅请求包含 `project_id/em_job_id/expected_saved_digest/snapshot_digest/spec`；审阅额外要求 `sample_observation`；spec 显式提供 host_block、host_pins、完整 expected_nets、control、diode_blocks 和 task。已连接的两测量端口是前提；准备使用现有 Python 任务函数创建或更新并启用一个 SP 叶任务，同时将支持的独立外加 DC 与 AC/HB 源幅值置零，逐项核对控制支路 50 Ω、端口阻抗和原生拓扑后保存。GUI 样本数观察为带 SHA256 的独立 JSON，不冒充原生 getter。运行须引用成功审阅、相同保存摘要与 EM 世代，执行单一 SP 叶；读取须引用成功运行和实际正 Run ID，比较四条复数曲线和完整实际频率轴。项目身份、源连接、控制负载、输入摘要不匹配时拒绝；部分写入或运行不确定保留围栏。只经离线测试，宿主 EM 复用、二极管模型身份、原生求解及结果归属仍需实际工程验收；不授权 CST HB。具体输入与能力见 `docs/guides/diode_workflow_integration.md`。

## 所属工程的原生求解状态只读

`inspect` 可选 `native_solver_status=true`，必须同时提供 `native_readback=true`、`read_only_review=true` 与已保存工程的 `expected_digest`。此模式只借用 worker 已持有的精确工程句柄，不启动 worker、不 attach、不读取或更改几何、不保存、不求解。逐项查询官方 Python SDK 的 `get_active_solver_name`、`is_solver_running` 和 `get_solver_run_info`，保留字段来源、工程身份、时间、原始值和状态；空值、异常或不匹配类型不伪装为成功。`get_active_solver_name` 只代表求解器名称，不证明 Direct。运行信息可能属于当前或上次计算；`is_solver_running=false` 不认证整个 DS/后处理或工程空闲。需实际 worker 广告 `native-solver-status-v1`，离线测试不证明真实 SDK 可用。活动网格类型及 Direct、残差、各实体局部网格、自适应、完整采样表当前不由此接口声称读回。


## 空工程参数初始化

`initialize_parameters` 仅用于未绑定工作流的已保存工程。提交前校验完整参数名、表达式、依赖顺序和审阅摘要，并要求已运行且兼容的空闲所属 worker；不启动或重启 worker。执行前核对原生实体为空且无同名参数，使用现有 `app.paras`，逐项读回表达式与有限数值并保存；写入可能部分发生时保留不确定状态。它不声称已检查全部曲线等几何类别，也不启动求解。接口仅经离线测试，实际原生读回与保存仍需所属会话验收。

## 已退出 worker 的静态失败围栏恢复

`begin_dead_static_worker_recovery` 只接受原静态准备失败、后续成功保存的明确任务回执、原 DE 身份、全部保存摘要和完整电路快照摘要，并要求明确确认旧 worker 进程树不存在和 DE 空闲。它冻结队列，以精确 PID 借用既有 DE 验证标签、参数、完整电路与空闲状态，再进入原有受控交接；保留原失败回执和围栏，不重开工程、不重放操作。旧 worker 的完整进程身份仍存活、任务未完整返回、现场不匹配或原生核验失败时拒绝或保持冻结。该入口不运行求解，实机验收另计。

Python：`manager.begin_dead_static_worker_recovery(session_id, credential, **review)`；CLI：`begin-dead-static-worker-recovery --review-file <JSON>`。`review` 包含 `failed_job_id`, `completion_job_id`, `project_id`, `snapshot_digest`（完成回执 `after` 的规范摘要）, `environment_identity`, `worker_identity`, `project_digests`, `review_note`, `confirm_no_worker_processes=true`；若后续需要静态排除及保护运行，另传 `require_self_em_exclusion=true`, `require_guarded_static_run=true`。成功返回 `stop_requested` 后由原工程所属会话继续 `finish_native_worker_handoff` 直至 `complete`；保持原失败和 `needs_reconcile`。若原生审阅失败，队列仍冻结，先调查现场，禁止自行修改状态或重放。

0.3.81 将旧 worker 已不存在记录为 `dead_worker_absence_verified_at`，不虚报旧 worker 的主动退出确认；继续沿用相同交接检查。0.3.80 的该新入口不应使用。

0.3.83 起，当旧 PID 已由其他进程复用时，恢复入口按 PID、启动时间和映像的完整身份区分；核查进程快照中仍存活且出生于旧 worker 生命周期的直接子进程，并重复核对旧身份和原生现场。唯一例外是完整身份匹配、需要保留的原 DE 本身；其他旧子进程仍拒绝。不终止占用 PID 的进程。进程快照不能证明已退出中间进程的历史后代均已消失，仍须由所属会话核实整个旧进程树后明确确认；身份或检查不可读时拒绝。

## Fenced 3D archive recovery

`review_model3d_archive_postopen(session_id, credential, *, expected_token,
expected_history_sha256, reviewed_messages, review_note, confirm_reopened=True)` reads an already-reopened target after the exact native-message
refusal. It never calls restore/close/open/save. It requires close intent, preserved
quarantine, exact staged/source/current good SHA, intact original backup, original
DE/sole target, stopped worker, full expected parameters/ports, and exact history
hash with the failed command absent. Only the exact reviewed three INFO messages
about non-ASCII history, its numbered block, and schematic tasks are supported;
WARNING/ERROR, other INFO, unreadable or changed messages refuse. The review and
original messages are retained; geometry/solver certification stays false. Success
prepares the existing new-worker handshake, leaving the original failure fenced
until that handshake and subsequent targeted reconcile complete.

`review_model3d_archive_drift(session_id, credential, *, expected_token,
review_note, confirm_preclose=True)` is an explicit controller review for the
exact pre-close `Failed companion changed since its verified backup` refusal.
It requires the original stopped worker/DE/tab, unchanged .cst/source digests,
intact full backup, no close intent or restore artifacts, and full native review.
Only exact `Temp/DataStore/SimProps/registry.db` or canonical UUID leaf changes
may be retained as audited temporary drift; every other content change refuses.
Full manifests and changed-file copies are kept under a new append-only audit
directory. It restores only the same transaction's stop_requested phase; it
does not close, copy over the project, restart a worker, or clear the fence.
The next finish repeats full content comparison and preserves a fresh Temp delta
after native observations and before recording close intent. Post-close companion
is still preserved whole. Metadata-only differences do not count as content drift.

Recovery backup excludes only the owned CST companion root's exact `Model.lok`
temporary lock. Its stat metadata and explicit content-not-backed-up reason are
recorded separately; no other name, nested lock, or PermissionError is ignored.
While still recovery_reviewing, the same transaction may reuse an empty before/
directory only if no before_manifest.json exists. Partial/nonempty snapshots and
claimed native mutations cannot use this continuation.

Port inventories preserve the native integer mode count: Discrete accepts >=0
(CST 2026 reports 0); Waveguide requires >=1. Booleans, non-integers and negative
counts are refused. No normalization from 0 to 1 is permitted. This applies to
the generic `port_inventory` reader and recovery `expected_ports` alike.

`SessionManager.begin_model3d_archive_recovery(session_id, credential, **review)`
and `finish_model3d_archive_recovery(session_id, credential)` are controller-side
maintenance methods, not queued operations or hot reload. Begin requires one
registered open project (closed registrations and their saved digests remain intact),
a finished matching returned-native-error model_api/history job, exact
old/current/source digests, full DE/worker identities, reviewed expected native
parameters and port inventory, a forbidden failed-history fragment, and explicit
idle/discard/worker-exit risk confirmations. The extracted source .cst must be
outside the target and its companion tree; ZIP extraction is not performed here.

The existing cooperative worker protocol freezes all submissions before native
review. The old worker exits normally only after the failed disk scene is copied
and verified. The controller then closes only the original tab without saving,
quarantines the complete old companion directory, restores the exact source .cst,
and opens that same path in the same DE. It never merges partial archive evidence
into the new companion tree. Missing native dependencies/messages or mismatched
parameters/ports/history leave the transaction frozen. Once mutation is claimed,
an interrupted/failed action is never automatically replayed.

The ordinary nonce-bound preserved-DE replacement handshake then gives the new
worker fresh handles. Completion returns to `needs_reconcile`, not ready; the
original failed job/error stays unchanged. Old EM/HB evidence is invalidated.
Only after native review and handoff may the owning session reconcile the exact
original job. No solve/rebuild/save or generic History deletion is performed.
CLI: `begin-model3d-archive-recovery --review-file ABS.json` and
`finish-model3d-archive-recovery`. Python calls the corresponding
`SessionManager.begin_model3d_archive_recovery` and `finish_model3d_archive_recovery` methods.

## Explicit Qt History Error acknowledgement

`cst_solver.qt_history_error.inspect(pid=..., hwnd=..., expected_creation_time=...)`
reuses the bounded UIA snapshot reader. After reviewing the complete fresh message,
`acknowledge(snapshot, authorization_note=...)` permits only exact titles
`History Error` or `CST MICROWAVE STUDIO - History Error`, one enabled `OK`, and
optionally one `Details >>` button. Radio choices, other buttons, incomplete or
stale snapshots are refused. Identity and exact text/control state are rechecked
inside the bounded action process. This never accepts a generic dialog, selects
a retention policy, changes a session/job, or certifies recovery. Timeout leaves
the action indeterminate; inspect and read the original job, never blindly retry.

## HF Tet adaptive pass lower bound

`configure_tetrahedral_mesh.adaptation.min_passes` is a strict integer >=2,
matching the observed CST 2026 MinPasses range error. A supplied max_passes must
also be >=2 because it cannot be below a valid minimum; its native lower bound
has not been independently tested. delta_s_checks retains its separate >=1 rule.
The shared normalizer checks the entire model_api batch at submission and again
at execution, before earlier writes or native project access. Sparse requests do
not insert or change an omitted minimum. A fixed-mesh probe uses explicitly
disabled adaptation, not invalid one-pass adaptation limits.

## Bounded UIA text fallback

`cst_solver.mesh_input.read_saved_options(path)` decodes a stable, bounded saved
`Mesh_Input.Options.tet` definite-length CBOR file without importing CST. It
returns all attributes, file format/version and SHA256; it does not infer the
active DE settings, per-element order, convergence or job binding. Unsupported,
truncated, duplicate-key, nonfinite and changing input fails explicitly.

`cst_solver.result_cache_dialog.inspect(pid=..., hwnd=...,
expected_creation_time=...)` reads one exact UIA window. `select(snapshot,
authorization_note=...)` selects only `Store current results in result cache`;
`confirm(snapshot, authorization_note=...)` requires a separately collected fresh
snapshot with that option selected. Both re-read all controls and identity inside
the action subprocess before acting. They are explicit UIA calls, not session
jobs or CST SDK calls; no automatic monitor response is registered. Snapshots
expire after 30 seconds, and unknown/incomplete dialogs are refused. A timed-out
action is indeterminate and must never be retried blindly. Returned actions do
not clear a session fence or establish original-call completion/cache integrity.

`cst_solver.run_status.inspect_owned_run(app, *, job_reader, expected_pid,
expected_creation_time, expected_project)` accepts an already owned application
and a fresh read-only original-job callback (normally `SessionManager.job`). It
never attaches, opens, submits, stops or upgrades. It checks exact process and
open project identity before querying the existing Model3D getter, reads scoped
dialogs and the native log tail, and repeats identities and job observations.
Each observation has its own time/error; they are not an atomic snapshot. DS
scope, resource sampling and computational progress remain explicitly unknown.
The log tail is diagnostic only, never full EM qualification evidence.

`cst_solver._dialog_uia.read_content(hwnd)` remains read-only and does not load
the CST SDK. An empty Control View body triggers a separate Raw View read within
one four-second total budget. Text/Value patterns may supply text omitted from
Name. Both attempts remain in `read_attempts`; missing or truncated content is
never permission to answer a dialog. This is Windows UI Automation, not a CST
native API, and does not establish solver idle or cache preservation.

## HF Tet curvature order

`curvature_policy` additionally accepts exactly `automatic` or `fixedorder`,
mapped to `MeshSettings.Set "CurvatureOrderPolicy", "..."` in the Tet group.
It is independently sparse: policy alone preserves stored order, order alone
preserves policy. For an explicit fixed-order trial submit both fields together.
The token fixedorder is evidenced by owner-captured CST 2026.1 UI-generated
history, not inferred from its label. Policy requests require actual worker
`hf-tet-curvature-policy-v1` at submission and execution; a combined order/policy
request requires both capabilities. Off/guessed aliases are rejected.

`configure_tetrahedral_mesh(settings)` accepts optional `curvature_order`, a strict
integer in `{1,2,3}`. It emits only `MeshSettings.SetMeshType "Tet"` and
`MeshSettings.Set "CurvatureOrder", "N"` for this field, without changing field
basis order, accuracy, geometry, ports, defaults or CurvatureOrderPolicy. Omission
preserves existing settings. Order 1 disables mesh curving; 2/3 have official
second-order-element guidance. This is not an expanded general numeric range.

Both model_api submission to a live worker and execution require
`hf-tet-curvature-order-v1`, alongside the existing content-bound history and
settings-only capabilities. Entire batches validate before mutation; pure settings
save without Rebuild/solve. Use `SessionManager.submit` or the owning session CLI.
No dedicated getter is established: readback_verified/mesh_verified remain False.
Automatic policy interactions and effective order need native acceptance, not a
claim of fixed mode. See [source and boundaries](guides/hf_tet_curvature_order.md).

## Content-bound typed settings history

Mesh, FD frequency, FD parallelization and FD linear settings now append a full
SHA-256 of their generated VBA (CRLF/CR normalized to LF) to the history caption.
Different sparse command content no longer shares an adjacent caption; identical
content retains a stable caption. Command order and string contents are preserved,
with no merged defaults, geometry/port edits or extra Rebuild. Receipts expose
`history_caption`; this is submission evidence, not native persistence readback.
The registered model_api route requires `content-bound-settings-history-v1` on
existing workers at submission and execution, including mixed batches. Workers
are never automatically restarted. Existing lost history is not repaired.

## HF Tet low-frequency controls

`configure_fd_linear_solver(settings)` additionally accepts sparse strict boolean
`low_frequency_stabilization` and `allow_float_direct_solver`, mapped respectively
to documented FDSolver.LowFrequencyStabilization and SetAllowFloatDirectSolver.
Omitted fields are not emitted; no defaults, solver type/order or AccuracyTet are
changed. Both are for the general-purpose tetrahedral frequency-domain solver;
float Direct is permitted by CST only when AccuracyTet is strictly greater than
1e-6. At a 1e-7 target the documented float permission does not apply. The IE-only
UseDoublePrecision command is not used. No Direct defect-correction option is added.

The session model_api route validates the complete batch and requires
`hf-tet-lf-controls-v1` at submission to an existing live worker and at execution,
including mixed batches and keyword settings. Existing settings-only batches save
without Rebuild or solving and retain workflow invalidation; mixed geometry batches
keep their existing rebuild behavior. Use the existing owning-session
`model_api` operation through `SessionManager.submit` or CLI submit. No dedicated native getter is established; receipts
keep readback_verified=False and do not certify effective precision, convergence
or result retention. Installing the plugin does not upgrade a running worker.

## Picked discrete face-port creator

`create_discrete_face_port(r0, id_val, fold='', invert_direction=False, *,
label='', monitor=True, p1=(0,0,0), p2=(0,0,0))` creates a linear S-parameter
face port from two previously picked edges. The legacy `discrete_port` alias
has the same options. SetP1/SetP2 always use picked=True: coordinates are
references, not free-space endpoints. CenterEdge=True; global coordinates,
no projection. Label, monitor and direction are explicit creation settings,
not automatic preservation of an existing port. Empty fold is accepted for
compatibility; nonempty folders are refused (no documented FacePort.Folder).
String expressions are retained; control characters and VBA quotes are refused
in expressions. Labels are escaped as VBA strings.

The explicit session model_api route validates the entire batch before native
access and requires `picked-face-port-controls-v1` on a live worker at submission
and execution. Installing a new plugin does not update an existing worker.
Do not upgrade a busy worker. This is a creator, not an audited replacement
transaction: same-ID edge-to-face use requires separately recorded original
properties, ordered edge picks, and native verification of target and all other
ports. It rebuilds geometry and invalidates prior EM evidence. No main-model
conversion or numerical convergence is implied by this API coverage.

## Picked lumped face element

`setup.create_lumped_face_element(name, *, r=0, l=0, c=0, element_type='RLCSerial', p1, p2)`
creates a monitored CST `LumpedFaceElement` between two ordered edge picks.
Use `pick_clear` and two `pick_edge_at` calls on the intended solids before
creation. For a contact inside a metal face, `set_edge` can define a reviewed
contact segment. The two reference coordinates use picked=True. R is in Ω,
L in H and C in F. The element accepts RLCSerial or RLCParallel and uses
the picked order without inversion or projection. The explicit session
`model_api` route requires `picked-lumped-face-element-v1`. For an EM port
whose diode is connected on the schematic use the discrete face port above.

## Existing schematic net attachment (development)

The bounded native adapter may attach an unconnected external-port endpoint to
an explicitly identified existing net, after checking its complete membership.
It must verify all net membership after `Apply`, preserving every original
endpoint, and report any partial native write as unverified. This primitive is
not a session route or authorization to run a protected S-parameter task.

An independent S-parameter task may be configured through a bounded native
helper with explicit frequency units, sweep range, point count and named
external-port reference impedances. Creation is conflict-checked and never
starts a solve. Properties with no supported native getter remain unverified;
the helper itself does not provide a protected session solve route.

Exploratory saved-EM evidence may be rechecked against the original failed
solver job, the bound workflow revision/generation, the native model log,
and a fresh read of the same positive Run ID. It remains exploratory and does
not create a formal EM receipt or authorize HB.

`prepare_exploratory_sp_network` (development) accepts the exact
`prepare_hb_embedded_network` fields plus `qualification_job_id`. It binds the
warning-bearing exploratory EM qualification to the matrix, fits DC using
the existing checked embedded-network builder, and replaces only the selected
embedded payload. It invalidates formal HB evidence; it is not HB permission.
It requires the new `exploratory-sp-network-v1` worker capability. Partial
native failure is fenced and the caller must inspect the original operation.
Before circuit configuration, the exploratory network receipt must still match
its source job, all saved artifacts and the current native embedded payload and
circuit topology. A stale or absent receipt is rejected before any write.
`run_exploratory_linear_sp` requires a successful bound
configuration receipt, unchanged payload/topology and a unique SP leaf task.
It must run through the owning worker and preserve the original failed EM job.
Its exact fields are `project_id`, `network_job_id`, `setup_job_id`,
`task_name` and nonempty task-scoped S-parameter `expected_results` containing
`tree_path` and `run_id`; it always requests `reuse=never` and `mode=network`.

`configure_exploratory_linear_sp` binds a named SP task and new external
ports to an existing exploratory network receipt. Its inputs are `project_id`,
`network_job_id`, `task` (`task_name`, `frequency_unit`, `fmin`, `fmax`,
`samples`, `port_impedances`) and `ports` (each `name`, `position`, `net_name`,
`expected_members`, where members are native kind/name/port-index triples).
The existing schematic must have no external ports; all new ports and their
reference impedances are explicit. No existing tasks, blocks or endpoints may
be replaced. A partial native
write is fenced; all task settings without supported getters remain unverified.
The exact source, task, topology and saved project identity bind the solve.
The selected task's frequency unit is read with documented `GetUnit("Frequency")`
and must match the request; native acceptance is still pending. Sweep sample
count and constant port impedance lack verified readback and remain unverified. The solve gate
therefore refuses every current setup until these native readbacks are supported;
the setup preflight also refuses before making any circuit changes. The entry
point is not yet runnable. These are exploratory commands only; no
live CST execution or DE handoff was performed.

For each SP port the native task getter must report impedance type `Constant`
and source type `None` or `Signal`. `GetConstPortImpedance` is documented with
two ByRef strings; a returned constant alone does not establish that it is used.
Its Python ABI and live native execution remain unverified.
The SDK-free `cst_automation.sp_impedance_bridge` builds a project-bound,
token-bound VBA ByRef query and parses its bounded receipt. It never connects to
CST or writes a file; building/parsing is not native verification and does not
open the SP setup/solve gates. The specific schematic identity is not yet
verified; same-named tasks in different schematics are not distinguished.
Numeric strings using a decimal comma are rejected rather than guessed.

The owning session circuit build operation `read_sp_impedances` accepts exactly
`operation`, `task_name`, `ports`; it requires an already open,
cached project in the existing live environment. It executes the project-bound
ByRef query into the session audit directory and parses the token-bound receipt.
No project save, task update or solve is performed. The worker checks the owned project.
schematic identity, native ABI and actual idle remain unverified. This operation
requires worker capability `sp-impedance-read-v1`; it does not release SP gates.

`cst_solver.circuit.linear_sp.inspect_existing_linear_sp(schematic, task_name,
ports)` reads only documented task/port getters from an already owned schematic.
It requires an exact nonempty unique port list matching native enumeration, an
existing S-parameters task and returns task properties, units and port source and
impedance types. Sample count and impedance values remain unsupported; the
separate offline `sp_impedance_bridge` can build a ByRef VBA query but neither it
nor this reader certifies the schematic identity, native ABI, source-free operating
point or a solve. This low-level reader is not registered as a session operation,
and must not be used to bypass the session's existing guarded submit path.

Circuit `inspect` now attempts complete native property enumeration for Voltage DC
Source, Voltage Signal Source, Current DC Source and Current Signal Source blocks.
Values and units are returned as native strings; failures are in `unknown` and do
not establish a zero operating point, source isolation or task-specific behavior.

Native S-parameter task readback on CST 2026 rejects `GetPortSourceType`; static
SP inspection and the impedance query must not call it. Source type readback is
reported unsupported and independent source-zero evidence remains mandatory.
Partial task errors retain the exact native call stage and underlying exception.
Initial SP task creation and existing-task completion use the same task-setting
primitive: matching boolean properties are read rather than written, while the
requested sweep and constant impedances are explicitly configured.
`cst_solver.circuit.linear_sp.complete_existing_linear_sp_task` compares a
caller-reviewed native task snapshot before setting only that task's sweep and impedances. It does not
create a task, alter nets or save. Its presence alone cannot release a session
fence or replace a protected recovery and handoff.
It reads matching boolean settings and records them without rewriting; the sweep
is still explicitly configured because the native sample-count getter is unavailable.

For a no-new-EM static run, a future guarded run route must verify the actual
leaf task and its children, the embedded network identity and the task's effective
3D dependencies before submission. An unconnected self-MWS schematic block alone
does not prove that task initialization cannot trigger 3D work; if that behavior
cannot be established, the run must be refused. No existing static run route
provides this guarantee yet.

`exclude_unconnected_self_em` is a fenced session operation for an explicitly
reviewed static-only copy after successful task completion. It binds the original
failure, completed task receipt and exact saved circuit, proves the self-MWS
block is absent from all net/subnet memberships, and compares other circuit data,
native 3D parameter/solid and port inventories, 3D model files and embedded
network hashes. It remains fenced and does not solve. The documented DES
Block.Delete acts on the selected schematic block; native acceptance of its effect
on the linked 3D project is still pending. Inventory equality does not certify
all geometric or physical properties and is not a run authorization.
`read_fenced_static_impedances` separately reads both numerical impedances on the
same excluded circuit, and records the original bridge's native-verification
limitations; it neither saves nor runs a solver.

`run_fenced_static_sp` checks the enabled leaf S-parameters task and its native
CST network settings, source amplitudes and control termination, the exact retained
Touchstone payload and DC-through-band coverage, complete file dependencies,
measurement-port topology, observed native impedances and an explicit whitelist
of circuit block types. Remaining 3D links, unknown components, task children or
unsupported file dependencies fail before Update. The target task alone is updated;
four native task-scoped S-parameter paths are uniquely resolved from the resulting
tree rather than guessed before the first run. It archives the full complex current
curves, checks the actual frequency grid, and compares common positive Run IDs to
those curves. `read_fenced_static_sp` reads an explicit positive ID and refuses it
unless its full content and parameters match the preserved current run. A match
does not independently certify historical-ID freshness or persistence. Both routes
remain fenced and have offline tests only; structural absence of 3D dependencies,
observed task execution and numerical acceptance are separately reported.
`SessionManager.accept_completed_static_recovery`
(CLI `accept-completed-static-recovery --review-file ABS.json`)
clears only the original preparation failure fence after successful saved run and
positive-ID read receipts are independently matched and the current native
circuit is reviewed. It retains the original failed job and does not certify
source qualification, historical-ID freshness, device performance or an HB gate.

`cst_automation.process.hidden_console_flags(existing=0)` prepares creation
flags for an explicitly noninteractive child. On Windows it adds
`CREATE_NO_WINDOW` unless the child is already detached; a conflicting
`CREATE_NEW_CONSOLE` or detached/no-window combination is rejected. Existing
process-group flags and caller-owned pipes remain unchanged. Interactive CST and
user-facing terminals must not be routed through this helper.

`SessionManager.begin_failed_static_worker_handoff`
(CLI `begin-failed-static-worker-handoff --review-file ABS.json`)
freezes an exact returned `prepare_static_sp` failure and binds the full reviewed
native circuit digest, saved disk digests and exact DE/worker identities. Existing
`finish_native_worker_handoff` checks the circuit snapshot before and after
worker replacement and returns to the original fence. The saved digest continues
to describe the old disk image until a separate save succeeds. The session
operations `capture_failed_static`, `inspect_failed_static_task` and
`complete_failed_static_task` require that completed handoff and the matching
original failure; they do not launch a worker or clear the fence. See the
integration guide for exact request fields. They require owner-confirmed DS idle;
3D idle and no dialogs are checked separately. These APIs have offline tests only.

`cst_solver.circuit.static_sp.detach_source_endpoint(adapter, net_name, endpoint,
expected_members)` is an explicitly mutating, low-level transaction primitive for
one existing voltage/current source block endpoint. It checks source type, all
native net and subnet memberships, then calls documented Net.RemoveComponentPorts
and verifies that no other net or subnet changed. It preserves no automatic rollback;
any failure after the mutation is a partial build requiring a session fence. It is
not a session route or a complete static-SP configuration; no caller may use it
to bypass protected workflow or imply a valid termination. Native array binding is
not yet verified. A full protected preparation/solve route remains required.

The session operation `prepare_static_sp` binds a saved owned project, complete
native snapshot digest, embedded network hash, explicitly reviewed port nets,
control chain and typed task configuration. It checks the supported serial control
topology and native source resistances, records the snapshot before writing,
zeros the supported sources and creates the reviewed ports and task. Partial or
uncertain writes require the owning session's failure fence. See
`docs/guides/diode_workflow_integration.md` for the exact request and limitations.
The native array binding, isolated source branches, impedance bridge and actual
solver behavior remain incompletely verified. This operation does not authorize
or perform a solve. Actual sampling coverage must be checked against resulting
complex frequency curves.

`cst_automation.static_sp_results.verify_curves` takes all four independently read complex
schematic curves from one explicit positive run ID and one matching parameter
combination. It checks the requested frequency unit, complete evenly spaced
grid, finite complex values and task-scoped paths; it preserves asymmetric S12
and S21. This is a data verifier only and cannot establish that a native task ran
or that the selected historical ID belongs to a new execution.

`cst_solver.circuit.static_sp.replace_probe_with_measurement_port`
attaches an already created free ExternalPort to an explicitly reviewed net before
removing its Probe endpoint; all other nets and subnets are verified unchanged.
It is a low-level transaction primitive, not an exposed session operation, and
does not create ports, isolate/zero every source, validate the resulting load,
create an SP task or authorize solving. A partial native change is fenced.

## Typed HF tetrahedral order controls

`configure_fd_linear_solver(settings)` additionally accepts `tet_order` as exactly
`First`, `Second` or `Third`, and `mixed_order` as a strict boolean. Enabling mixed
order requires an explicit tet_order in the same request (the maximum order).
Disabling it alone preserves the existing order. Commands are OrderTet then
MixedOrderTet. These are general-purpose HF tetrahedral settings, not IE/Hex
controls; the caller must verify the active method. Sparse calls do not change
geometry, ports, AccuracyTet, Delta-S, mesh adaptation, frequency or solver method.
They do change the numerical discretization, so prior EM/HB evidence is invalidated
through the existing workflow. Native readback, memory reduction and convergence
are not certified by the configuration receipt. Session requests require live
worker capability `hf-tet-order-controls-v1`, including mixed/keyword batches.
Official reference: CST 2026 Online Help,
`mergedProjects/VBA_3D/special_vbasolver/special_vbasolver_fdsolver_object.htm`,
OrderTet and MixedOrderTet. Example settings:
`{"solver_type":"Direct","tet_order":"Second","mixed_order":true}`.
Fixed First requires `{"tet_order":"First","mixed_order":false}` explicitly;
it is a new accuracy/convergence trial, never permission to lower acceptance thresholds.

Native handoff begin additionally accepts `worker_ownership="borrowed"` (default)
or `"owned"`. Borrowed requires confirm_borrowed_worker=True and no owned flags.
Owned requires confirm_borrowed_worker=False, confirm_owned_worker=True and
accept_owned_worker_exit_risk=True, in addition to all existing idle/save/trial
confirmations. Ownership is a reviewed caller assertion, not a new native getter.
The owned route explicitly accepts that native destructor exit may lose the DE;
exact-DE rechecks still freeze on loss, with no create/reopen fallback. It is not
certified by the separate small-project owner-process exit observation. Record
ownership and risk acceptance in the durable audit and reject changed retry inputs.

## Explicit preserved-DE worker handoff (limited native acceptance)

The owning session also reports 0.3.46 owned-worker acceptance on an independent
synthetic-data project and a reviewed engineering target, preserving the original
DE, tabs, parameters and current result tree. Existing matrices remain unqualified;
no EM/HB or matrix-value-equivalence certification follows. See VALIDATION.md.

The owning session reports 0.3.44 acceptance on an independent small project with
synthetic stored data, including failed-launch recovery and client interruption.
No EM computation or physical-result certification; see VALIDATION.md for scope.

Startup separates the Popen launcher from the actual Python worker. A one-use
inherited nonce, exact live launcher/parent identity and expected interpreter image
authorize registration under worker/state locks, before any native acquisition.
`recover_native_worker_handoff(session_id, credential, *, expected_token,
expected_launcher, review_note, confirm_no_worker_processes=True)` handles only
failed pre-admission launches: exact consumed attempt, absent old/launcher processes,
available worker lock, no admitted worker/readiness, unchanged frozen baseline and
fresh native readback. Caller reviews absence of the entire failed process tree,
including orphan children. Recovery archives the attempt, rotates its token and
returns to stop_requested without launching. CLI `recover-native-worker-handoff
--review-file <json>` uses the same manager method and guard. Post-admission failures cannot use this recovery route.
## Explicit preserved-DE worker handoff

`SessionManager.begin_native_worker_handoff(session_id, credential, *,
environment_identity, worker_identity, project_digests, review_note,
required_capabilities, confirm_saved_tabs, confirm_borrowed_worker,
accept_unverified_native_handoff, worker_ownership="borrowed", confirm_owned_worker=False,
accept_owned_worker_exit_risk=False)` freezes an idle, unfenced native session.
Save/trial confirmations must be true; ownership confirmations follow the mutually
exclusive rules above. The old worker must advertise cooperative-worker-upgrade-v1.
Identity and complete registered project digest maps must match current saved files.
This explicit opt-in does not change ordinary worker-upgrade's live-DE refusal.

`finish_native_worker_handoff` advances reviewing -> stop_requested -> starting ->
release_requested -> release_verified -> complete. Replacement launch is authorized
by a one-use token; final release requires a matching worker-owned native observation
no older than 2 seconds, otherwise a fresh token requests another check. It verifies
exact existing tabs, native EM idle and repeated full parameter snapshots
before requesting cooperative exit and after exit; the new worker repeats verification
before readiness. No create/open/save/close/rebuild/solve or force-stop is allowed.
All failures remain frozen, with diagnostic evidence; uncertain launches are never retried.
Schematic idle remains unverified. Review unsaved non-parameter changes separately. No guarantee of SDK destructor behavior is claimed before
native acceptance. Capability: preserved-de-worker-handoff-v1. CLI exposes
separate begin/finish-native-worker-handoff commands; ordinary resume cannot bypass freeze.

## Exploratory saved EM evidence for external ADS handoff

`qualify_exploratory_em` is a separate read-only owning-session operation,
requiring worker capability `exploratory-saved-em-v1`. It accepts the same
fields as `qualify_saved_em` except mesh delta and pass count, plus a unique
`acknowledged_warnings` list matching all warning texts in the source. It requires the
original returned-and-saved warning-only failed solve, unchanged workflow and
saved digest, no latched monitor failure, a ready/idle session, the complete
positive-ID saved matrix and parameter combination, and current-run terminal
and per-excitation residual evidence. Required frequency coverage is explicit;
no extrapolation or inferred DC is accepted. The receipt retains warnings,
native source and data hashes with `mesh_convergence=unknown`,
`solver_verified=false`, and purpose `exploratory_ads_handoff`.

The receipt is an evidence inventory for external ADS workflows. It does not
export a Touchstone, write an EM qualification into the workflow, pass its HB
gate, authorize a solver, or certify mesh convergence. Callers must preserve
port/reference mapping and independently compare any exported file to the fixed
native run, qualify frequency/DC coverage, and document all model limits. Only
offline tests are currently available; a live old worker is rejected rather
than upgraded or bypassed.

## Accept an explicitly reviewed external save while ready

`accept_saved_baseline` is an explicit session submit operation, capability
`reviewed-saved-baseline-v1`. It never opens/closes/saves/rebuilds/solves a CST
project or launches/restarts a worker. An already-running compatible owning
worker and exact live environment are required. An old worker is refused.

Exact params: `project_id`, `old_digest`, `new_digest`, `environment_identity`,
`expected_parameters`, `expected_blocks`, `expected_block_properties`,
`review_path`, `review_sha256`, `review_note`, `authorization_note`,
`confirm_saved_tab=true`, `accept_external_save=true`.
Digests are lowercase SHA-256; old_digest must match the registration, new_digest
the different current file. The absolute review JSON must match review_sha256.
The environment identity is the complete recorded PID/start/image object.
expected_parameters is the complete native name -> {value: finite real,
expression: exact string} mapping. expected_blocks is the complete schematic
block name -> native type mapping. expected_block_properties is block name ->
{property: finite number or exact string}, for reviewed source/load settings.
These maps must come from actual review, not defaults or guessed names.

Only ready CST sessions, no other active/unknown tasks, no launch/close intent,
no diagnostic fence, and an existing registered open tab are accepted. Checks
run at submission and execution; execution borrows that exact already-open tab,
checks native EM idle before/after, all parameters/expressions, complete block
types and specified properties, and existing workflow EM assertions. Workflow
target parameter values must be unchanged; this operation does not authorize
external parameter changes or silently widen the approved parameter ranges.
CST circuit-idle and absence of unsaved edits still require explicit caller
review; no unsupported native getter or whole-model equivalence is invented.

Commit rechecks file/review/identity/session under registry + state locks and
atomically records the audit and new saved_digest, increments EM/HB generations,
and clears em_receipt/evidence/network_fit/network_update. The sticky network
requirement remains. Old failed jobs, last_error and last_resolution are not
modified. Request replay returns the original receipt; a stale queued review
cannot accept a later save. This is baseline adoption, not geometry/result/solver
acceptance. Normal write preflight and reconcile remain unchanged. Read-only
refusals preserve ready; monitor failures or uncertain persistence still fence.

## Read-only geometry review dialog preflight

Before bounded native geometry getters, `inspect(read_only_review=True)`
checks the recorded DE identity, performs a fresh synchronous dialog check
scoped to its PID, and rechecks identity. An active blocking dialog or scan
error refuses the review before getters; error details retain the dialog or
scan failure. Previous `runtime_diagnostics` are returned as
`prior_dialog_diagnostics`, not treated as a current observation or erased.
The independent current-job monitor remains active and retains any failure
latched during the operation. This read-only path neither resolves the fence
nor certifies idle, geometry, solver, or persistence. Native execution of this
new preflight remains unverified; offline tests use substituted dialog scans.
Workers containing it advertise `geometry-review-fresh-dialog-v1`; a live
older worker retains its prior behavior until safely replaced. This marker
is informational and does not bypass the existing read-only review guards.

## Cooperative worker upgrade (bounded)

`begin_worker_upgrade(session_id, credential, *, required_capabilities=[...])` freezes
new submissions using the existing `closing` state, under the same locks as
submission, after checking no active journals, no fence, and a live worker
advertising `cooperative-worker-upgrade-v1`. The old worker acknowledges and
exits on its own without explicitly calling an application close. `finish_worker_upgrade` is
repeatable: it waits for acknowledged old-process exit, launches a replacement,
then unfreezes only after the new worker publishes its startup acknowledgement
and every required capability. An unavailable capability leaves it frozen.
The maintenance record persists across interrupted calls. Pending or failed
steps stay frozen; an uncertain launch is not automatically repeated. No task
is replayed or rewritten. CLI exposes
`begin-worker-upgrade --require-capability NAME` (repeatable)
and `finish-worker-upgrade`, using these same manager methods.

Legacy workers lack this capability and are rejected before freezing. This
initial implementation refuses a live native DE; Python process exit and CST
DE persistence together have not been validated. For CST the recorded DE must
be demonstrably absent and there must be no uncertain creation intent. The
manager checks for pending work and a live DE. The protocol has only
fake-backend tests and does not establish native worker/DE acceptance.

## Model frequency band without full rebuild

An isolated session `model_api` batch containing `set_frequency_range` and
other settings-only methods uses the existing native `Solver.FrequencyRange`
history command, checks messages and saves with `validate_model(rebuild=False)`.
It requires worker capability `model-band-no-rebuild-v1`; older live workers
are rejected before queueing. A mixed geometry batch still performs a full
rebuild. Model band is separate from `configure_fd_frequency` sampling and
adaptation rows. No-rebuild does not prove native result history retention,
band readback, DC coverage or solver convergence; archive and independently
verify native IDs, data and save/reopen on the authorized project. This route
has offline tests only, and no project or solver is operated by this change.

## Selective reconciliation of session jobs

`SessionManager.reconcile(..., resolve_job_ids=[...])` resolves only explicitly
listed failed, blocked or needs_reconcile journals. The default is an empty
list; it never bulk-resolves historical failures. All `uncertain_jobs` and
needs_reconcile journals must be selected before the session can become ready;
when no uncertain journal is recorded and `last_error` identifies a failed
journal, at least one matching journal must be selected. Unknown IDs, duplicates, ineligible statuses or omitted
uncertainty fail before any mutation. Other failed/blocked records remain
unchanged. CLI `reconcile --review-file` accepts the same JSON field and calls
`SessionManager.reconcile`. This manager-side change requires the caller process
to load the updated runtime. It does not require a new worker capability and
does not by itself validate or resume a solver.

## Reuse of a reviewed adoption baseline

On exact owned-DE reattachment, an absent saved tab may use its existing
`adoption_review` as its baseline review when session status is `ready`, there
is no uncertain job or launch intent, the saved record, adoption digest and
actual file digest match, and the authorized adoption path still matches the
registered path. Existing `last_resolution` matching remains supported. This
does not clear a fence, discard in-memory edits, replay a job, authorize new
work, or establish solver/geometry validity. A changed or unknown baseline
still requires investigation; explicit reload retains its stronger separate
review requirement because it closes a tab and can discard memory changes.

## Session status history snapshot

`SessionManager.status` and `resume` retain the full `jobs` list. The session
state is authenticated from an atomically published record; history filenames and
atomically published individual journals are read without `state.lock`. Thus the
response is not a single point-in-time snapshot: jobs can change or arrive while
it is assembled. Read the specific job again when making a recovery decision;
status itself neither changes a fence nor certifies worker startup or a solve.
Malformed or unreadable journals still raise rather than being silently omitted.

## ADS 2025 database compatibility helpers

`cst_automation.ads_compat.numbered_pin_point(instance, number)` selects the
unique numbered instance terminal and its unique pin's snap point. Missing or
ambiguous terminals and pins raise `ValueError`. `set_repeated_values(parameter,
values)` grows the repeated parameter with `repeats.clone()` before assigning
the values; it rejects empty input and does not shrink existing repeats. These
helpers accept caller-provided ADS objects and never import ADS or start a solver.
They have offline tests; the equivalent underlying operations were observed in
ADS 2025 Update 2 / DE API 620, not independently validated in other releases.

## 独立 DS 网络瞬态提交（开发中）

未绑定工作流的所属会话可以提交 `circuit`、`kind=solve`、
`settings={operation: "run_network_transient", task_name, expected_results}`；
仅当实际原生任务是 `transient` 且 `circuit simulator` 为 `cst`、并且没有子任务时
才委托既有 `run_checked(mode="network", reuse="never")`。绑定了 EM→HB 工作流或
存在保护标记的工程仍不得使用该入口绕过保护。此入口尚不支持 MOR 强制命中或
独立原生取消/截止，携带这些选项会在启动前拒绝；原生工程实机验证待完成。

## LF/DC fitting and embedded Touchstone handoff

`prepare_hb_embedded_network` (worker capability `embedded-hb-network-v1`) is an
explicit owning-session operation; it never starts EM/HB. It requires project_id,
em_job_id, run_id, matrix_path/matrix_sha256, physical_port_ids,
native_reference_ohms, reference_ohm, low_frequencies_hz, frequency_atol_hz,
block_name, expected_payload_sha256, output_path, settings, and limits.
The matrix NPZ contains S, ports, and exactly one of frequency_hz/frequency_GHz.
Each LF point must have final-mesh Calculation/Accuracy records for every physical
port below native_sample_residual; interpolated curve rows do not count as solves.
This initial adapter requires the English adaptive-mesh/broadband log boundaries.
Positive-frequency rows are compared against the same saved native EM Run ID after
real-reference power-wave renormalization. Native reference impedances are explicit
reviewed inputs; this operation does not certify their independent port getter audit.
The new output must reside beside matrix_path; output and its derived _lf file
must not exist. Settings: accuracy_abs, maximum_poles, enhance_dc, passivate. Limits: fit_max_error,
dc_solve_residual, dc_max_singular, dc_reciprocity_error, roundtrip_error,
native_matrix_error, native_sample_residual. Frequency units are Hz except the documented native MOR fmax,
which is converted using the current schematic frequency unit getter.

A unique temporary TouchstoneProjectInternal block receives only matched actual LF
samples. MOR uses manual pole selection false, explicit maximum poles, DC/passivity
flags and Built-in method. Its exported scattering-form ABCD log, reference impedances,
ordered port labels and achieved error are checked. The code independently evaluates
LF residuals and D-C solve(A,B), DC linear residual/passivity/reciprocity, then writes
only the fitted zero row before unchanged positive-frequency normalized data.
The adapter-observable topology, probes, task identities and non-target blocks
are compared before and
after temporary block removal and target SetFile; the target is never deleted.

Only an existing exact native `TOUCHSTONE block` with sequential pins 1..N is accepted.
GetFile must resolve to a single regular payload inside this project's Model/DS/Block.
The original payload hash is checked before mutation; after save, the effective payload
must match the new file byte-for-byte and the observed circuit topology must still match.
IsCachingFiles is not called for this block type. Physical port IDs are retained in the
receipt and map positionally to the sequential target pins. The operation does not
reorder the supplied physical matrix or infer ordering from another block's UI pins.

The current EM generation/qualification is preserved. Failures fence the session and
retain failure receipts and generated artifacts; no automatic retry or rollback. Successful receipts bind
all source, LF, ABCD, DC-file and payload hashes and observed topology. HB still requires accepted
analysis evidence covering these artifacts, plus the existing native source/load checks;
HB execution rechecks embedded payload and topology. A failed/unqualified EM, changed
source, missing LF sample, duplicate temp/output artifact, wrong mapping or numerical
failure blocks the handoff. Installation does not upgrade a live worker. Offline tests
and historic native evidence are distinct from live acceptance of this new operation.

## Saved EM qualification after a contradictory SDK abort

`qualify_saved_em` is an explicitly registered session operation. It reads saved
3D results through the results SDK only; it never acquires a CST project/controller,
saves, rebuilds, solves, clears a fence, or rewrites the source failed job. It requires
normal human-reviewed idle reconciliation first, a ready session without other active
jobs, unchanged workflow revision/generation, and the exact saved project digest.
Only the narrowly identified run_solver/Aborted by user exception without monitor
failure is eligible. A timestamped CST 2026 English Model.log must establish one
same-window native start, mesh accuracy stop, broadband convergence, postprocess end,
and positive Run ID, without an abort/error or another run. The saved native run's
parameter combination and every ordered S-matrix entry are read; finite values,
frequency grid/coverage and required samples are checked. Requested mesh delta and
linear residual limits are independently parsed and checked. Source files and project
hashes must remain stable throughout this read.

Success creates a separate immutable qualification job receipt and an EM receipt
pointing to it. The original error remains; qualification is not SDK success or an
independent DC solve. Downstream evidence and network operations explicitly recognize
this receipt, while ordinary failed solves remain blocked. Unsupported log formats,
missing metadata, changed inputs, active/unresolved sessions or locked native data
fail closed and do not trigger a rerun. Native execution acceptance is not inferred
from a caller's boolean verification report.

## Guarded EM network fitting and HB file update

Session operations `fit_em_network` and `update_hb_network` (capability
`em-network-input-v1`) extend the owning workflow without rebinding its specification
or discarding a completed EM generation. Both require the current successful EM job.
They never start EM or HB and never create/delete/rename blocks or change connections.
Once fitting begins, HB requires a matching successful network-update receipt. EM
changes clear fitting/update evidence; subsequent circuit edits clear update evidence.

`fit_em_network` takes project_id/em_job_id/block_name/expected_type/expected_ports,
settings, and export_paths (A/B/C/D/log). Only intrinsic `CSTMWS`/`CST Microwave Studio` types with an empty/self native file
reference are supported; external blocks are refused before any setting write.
Numeric MOR settings specify fmax in project
frequency units, accuracy_abs, enhance_dc, passivate, method (BUILT-IN/IDEM), error_norm
(Max/L2), natural_impedances and reference_ohm. It checks current native EM assertions,
block type/ordered ports, CanUseMOR, all configuration getters before setters, then
readback, and calls documented Block.ExtractStateSpaceModel(fmax, ""). Exports must be
new files in the owning project's Export/ABCD directory with the block-name prefix;
any existing block-prefix files are refused rather than overwritten. Filenames/extensions must come
from the target CST version's export convention. The receipt hashes nonempty exports;
it does not certify the numerical fit, DC value or ABCD representation.

Optional sparse pole settings `manual_pole_choice` (boolean), `initial_poles`,
`maximum_poles`, and `pole_increment` (nonnegative strict integers) preserve omitted
native values. Initial/increment require explicit `manual_pole_choice=true` in the
same request; zero asks CST to estimate that value automatically. `maximum_poles=0`
also requests automatic estimation. When both initial and maximum are positive,
initial must not exceed maximum. The pole getters and setters are resolved only for
provided fields before any mutation, then each supplied value is read back. Existing
requests do not acquire new getter requirements. A partial failure may leave settings
changed; neither readback nor extraction proves fit accuracy or effective pole count.

`update_hb_network` takes project_id/em_job_id/fit_job_id/block_name/expected_type,
expected_ports/expected_file_sha256/path/sha256/reference_ohm/fmax_hz/max_fit_error.
The source and target ordered port names must match exactly; permutations are rejected.
The accepted EM analysis report must include all fitting exports and the new file,
and metric mor_fit_max_abs_error must be nonnegative and within max_fit_error. The
analysis is a trusted input, not an independent implementation of ABCD evaluation.
The file must be a full-matrix Touchstone v1 S/RI file with explicit real reference
impedance, ordered finite samples from DC through fmax_hz and the expected port count.
This older operation only supports a single-file uncached Touchstone file block.
Existing embedded `TOUCHSTONE block` inputs instead use the separately guarded
`prepare_hb_embedded_network` operation above; no cache-disable fallback is used. The original file
hash, type and ordered native ports are checked before SetFile; path, digest, ports
and cache state are rechecked afterwards and immediately before HB. The source/load
assertions in the bound HB specification remain mandatory. Partial failures are not
retried, and no rollback or raw-history fallback is provided.

These are typed native/API contracts with offline tests. Native Python getter binding,
actual export filenames/metadata and numerical ABCD-to-Touchstone conversion still need
engineering verification. Installing this version does not upgrade a running worker;
wait for the owning session to be idle before a normal worker upgrade. The operations
are explicitly exposed through existing `SessionManager.submit` and session CLI submit.

## Exact-ID waveguide port replacement

`app.replace_port_with_waveguide(id_val, settings, *, expected_type, preserve_ports)`
replaces only the explicit positive integer port ID. `expected_type` is Discrete or
Waveguide; `preserve_ports` maps canonical string IDs to expected native types and
cannot include the replacement ID. Settings require all three finite numeric ranges,
an explicit orientation, positive mode count and boolean port_on_bound; optional
shield and numeric reference_plane_distance are bounded typed inputs. Ranges must
form a nondegenerate axis-aligned face matching the orientation; project units apply.
This v1 interface deliberately does not accept symbolic coordinates.

Before mutation the session checks every target and preserved ID in the batch.
It enumerates native Port IDs/GetType/GetNumberOfModes, verifies
the target and preserved IDs, and builds the entire creation command using the
existing free-port wrapper. One history entry contains exact `Port.Delete(id)` and
creation under the same ID. Afterwards it verifies identical ID inventory, the new
Waveguide type/mode count and unchanged non-target type/mode observations. Native
query failure before deletion blocks the edit; failures during/after submission are
partial/unknown and never retried or rolled back automatically.

Session model_api explicitly registers the method and requires live-worker capability
`port-replacement-readback-v1`. Replacement batches contain only replacements with
unique target IDs; a preserved ID cannot be another target. They remain topology edits:
EM evidence is invalidated and the normal full rebuild/message/save stage remains.
After rebuild the final native port inventory is checked again before saving a success.
Archive required results before this topology change. Bounds, mode fields/impedance,
boundary compatibility and electrical usability of preserved ports are not certified
by type/mode readback; matrix renormalization is a separate numerical operation.

## Tetrahedral settings without a full history rebuild

Session `model_api` now also treats `configure_tetrahedral_mesh` as a settings-only
method. A batch consisting only of that method and the three supported FD settings
methods reads messages and saves with `rebuild=False`, preserving dirty-geometry guards
and invalidating prior EM workflow evidence. It never generates a mesh or solves.
Mixed geometry batches retain the full-rebuild path. Any settings-only batch containing
tetrahedral mesh settings requires worker capability `mesh-settings-no-rebuild-v1`;
`solver-settings-no-rebuild-v1` alone is insufficient.

This changes session orchestration only. It does not establish that legacy global
Mesh controls affect the active modern HF Tet group or that native CST preserves
all result IDs when settings change. No arbitrary MeshSettings keys, automatic
mesher switching, or unverified active-group quality controls are introduced.

## F-solver linear controls and settings-only session batches

`app.configure_fd_linear_solver(settings)` accepts sparse `solver_type=Auto|Iterative|Direct`,
boolean `limit_iterations`, and positive integer `max_iterations`. Setting an explicit
maximum requires `limit_iterations=True`; enabling a limit requires an explicit maximum.
Commands use `FDSolver.Type/LimitIterations/MaxIterations`, without Reset, solver selection,
mesh changes, rebuild, save or solve. A limit does not promise automatic Direct fallback.
The receipt records requested commands, with native readback and result preservation unverified.

Session `model_api` explicitly registers this method. Batches containing only
`configure_fd_linear_solver/configure_fd_frequency/configure_fd_parallelization`
validate the message queue with `rebuild=False`, save, and mark `settings_only=True`.
They do not certify geometry or clear a dirty-geometry guard; mixed geometry batches retain
the existing full-rebuild path. Workflow evidence is invalidated before setting changes.
These batches require worker capability `solver-settings-no-rebuild-v1` before queueing
to an already live worker. Updating source/plugin does not upgrade a running worker.

## EM 参数更新与结果保留

会话 `set_parameters` 更新参数后使用 `validate_model(rebuild_mode="parametric")`，
调用 `app.update()` 并检查异常及消息。当前封装使用 `model3d.RebuildOnParametricChange(False, False)` 刷新受影响的历史块，返回假值会抛错。后续 `solve` 调用 `run_checked`，不追加一次完整重建。变更前保存需要的复数结果与日志；按实际加载版本核查正 Run ID、存储参数和曲线。原工程记录过两组参数的四条 S 叶保留两个正 ID，该观察限于当时的工程与实现；保存重开需另验。
其他几何/历史操作仍走既有完整 `Rebuild`，CST 文档说明该操作删除全部结果，
执行前须保存所需历史。`validate_model` 默认保持完整重建，参数更新模式为显式选项。
这与配置原生 Parameter Sweep 是不同工作流，不能据此认定原生历史已保留；须在同一
工程以两组不同参数验证四条复数 S 叶的正 Run ID、参数组合及保存重开后的可读性。

## Schematic History 部分写入的定向恢复

`recover_schematic_history` 通过现有 `SessionManager.submit` / CLI 队列提交。参数含 `action="inspect"|"rollback"`、`project_id`、`failed_job_id`、`expected_digest`。inspect 可给 `parameter_names`、`block_names`，读取当前已打开目标标签。rollback 另需 `confirm_discard=True` 和 `review_note`，关闭该标签而不保存，再在原 DE 打开同一摘要的保存文件。保留原失败回执和 `needs_reconcile`，由所属会话审阅回退回执后按现有 reconcile 流程处理围栏。

入口仅接受当前围栏对应的、已结束且有明确 CST VBA 错误响应的 schematic history 失败。进程身份、项目归属、登记和磁盘摘要、其它任务、真实阻塞窗口均须核对。调用未返回、回执丢失、连接错误或监测锁存仍需单独审阅。保留部分写入可能性，回退只验证目标标签和 `.cst` 文件，不认证配套资源、几何或求解。详见[会话恢复](guides/conversation_sessions.md)。

## CST 2026 Quiet/Scripting 状态窗口

`cst_solver.dialogs.list_dialogs` 在确认窗口类、同进程 Qt owner、标题、两个按钮和完整正文后，将 `Quiet/Scripting mode is active and pop up windows are blocked.` 归入 `window_role="scripting_control"`。快照保留原始文字和按钮，返回 `blocking=False`、`error_code=None`。该提示描述手动交互受限，巡检不会仅凭它锁存 API 阻塞。正文读取失败、内容不符和其他需答复弹窗仍按现有规则判定。历史 job 的窗口身份以当时快照为准。

## HB 后处理：自动生成并保留每参数曲线

`cst_solver.circuit.hb_history.write_hb_history_template(destination)` 离线生成可注册的 `0D/single_run` 模板。通过既有 `register_python_result_template` 绑定在目标父任务的 HB 后；插件更新不绑定工程或部署运行时。`evaluate_hb_history(eval_params, calling_app, prj, settings)` 由模板调用，借用传入工程，不连接或启动 CST。

`run_hb_history(api, task_name, *, settings, expected_results, note="")` 在调用方已持有的工程上为一次 HB 父任务建立独立执行身份，委托既有 network `api.run_checked` 执行和保存，附加 `hb_history` 回执；不重试、重开或改变原有求解验证。手动 CST 父任务触发的模式需工程适配器提供独立、经核验的执行身份；保存由原生工作流负责，回调不嵌套保存。

工程适配器显式提供实际请求参数、匹配 EM 来源、有效 HB 点证据、存储参数读回及派生计算。模板只接受匹配存储参数和共同正 Schematic Run ID 的完整复谱，按同一执行内已配置的频率/方向积累。完整后自动归档并写入 `Results\HBHistory` 的独立参数/执行曲线，保留旧执行；未覆盖、冲突或失败不补值，也不覆盖已有叶。返回静态快照，原生参数存储、Navigator 与重开验证不因离线检查提升。配置与适配器契约见[自动刷新与参数历史](guides/hb_parametric_storage_and_length_results.md)。

## 2026-11-05：失败回执保留锁存监测证据与加载代码身份

worker 收尾在不覆盖主错误 code/message/原详情的前提下，将本任务 session_monitor.first_failure、final_snapshot、failure_latched 写入错误详情（有监测证据时），并在 job.completion_evidence 记录 prior_status、状态决策、原因、unknown/launch 与监测失败因素。首个监测失败即使最终 snapshot=clear 仍保留并阻止 returned_saved 放行；离线判定也读取回执内锁存证据。不以最后 clear 自动恢复、不改变监测严重性或重试未知写入，不回写旧 job。

job.worker_runtime 记录 worker PID、sys.executable/Python 版本、实现修订标记，以及实际加载的 worker 规则函数/已加载 operations.execute 的 code-object SHA256（marshal 版本另记）。不靠磁盘 HEAD/插件版本伪称旧 worker 已加载新代码；指纹为本机/Python 代码对象身份，不是跨机器通用发布签名。原始错误与完整几何/求解回执保留；监测快照不可用要明确记录，不能将证据缺失当 clear。

## 2026-11-05：几何验证的消息级别、已保存失败与只读审阅

validate_model 按原生 type 分级，记录 before/rebuild/合并消息摘要、rebuild_performed/rebuild_returned 及 dependency_validation=unknown。纯 INFO 不把正常返回的 Rebuild 判为异常，但非空 INFO/WARNING 仍 status=unverified；ERROR/未知或 Rebuild 异常为 error。消息正文不用于提升几何/依赖通过，外部源缺失不能因 INFO 或缓存存在自动通过。无消息的原 success 口径保留。

set_parameters/model_api/configure_sweep/3D history 的验证失败若有明确操作及验证返回、正常 Rebuild 返回和保存回执，worker 核对同工程/操作/任务身份与登记/磁盘摘要，且原 ready、无未知/弹窗/启动意图，保留 failed job、geometry_unverified/review_required 和 returned_saved，session 可 ready。不建立成功 checkpoint，不允许 depends_on 将该失败当通过；原 needs_reconcile、缺回执、Rebuild 异常、保存失败等继续围栏，不回写旧任务。

inspect 增加显式 native_readback=True/read_only_review=True/expected_digest，用于该几何错误围栏的原生只读审阅。要求已登记保存文件/摘要相同、原环境身份存活、无其他运行/排队/未知任务/弹窗，且目标标签实际已打开。只借用既有 app 或精确 attach 原 PID，不调用 Runtime.environment/project 恢复、不 open/activate/rebuild/save/solve、不消费消息队列或修改会话状态；只执行既有受限 getters。目标不在打开列表就拒绝。inspect 成功仅表示查询返回，geometry_verified=False、idle_verified=False，fence 保留；默认 inspect 在围栏内仍只返回元数据。

## 2026-11-05：首次 create/import 与旧工程恢复检查分离

create_project/import_project 在复制检查之后、登记新 project 意图之前取得/恢复原环境，并刷新当前登记快照；新 project 不参加这一步针对旧工程的恢复审阅检查。随后仍在原生 open/new/save 之前持久登记 saved=False 意图，保留中断/未知写入围栏和路径占用。adopt_project 及原 restore_reviewed_projects 的缺失旧工程审阅/摘要校验不放宽，不添加跳过全部 unsaved 的例外。

已失败且已有目标文件/登记的 import 不自动重试、不覆盖或重新导入：由所属会话核对原任务阶段、文件/配套目录、输入与目标摘要、原 DE 空闲，按现有授权通过 reconcile API 采纳全部登记工程的真实磁盘基线（不是手改 human_reviewed）。保留原错误与 resolution 审计，再沿同一 project_id 做 inspect/受控后续操作；原 request-id 仍返回原回执。缺文件、未知 native open/save 或未审阅状态继续围栏，不能因更新代码自动清除。

## 2026-11-05：已关闭过程工程的显式退休

`close_project` 增加可选 `retire=True, expected_digest=<64位小写SHA256>, review_note=<非空审阅说明>`。默认行为不变。显式退休只接受本会话 projects/<project_id> 内、已登记关闭/保存的 .cst 过程文件；登记摘要、请求摘要和磁盘一致，且 session ready、无未知任务/启动意图/已知弹窗、无其他 queued/running/needs_reconcile job、无目标缓存句柄。调用方确认正式交付和依赖不再使用该过程副本；API 不认证这条外部事实。

该分支在原 already_closed 返回之前处理，不调用 environment/project/save/close，不重开标签、不删文件，将同一记录从 projects 移至 retired_projects，保留原 lifetime、摘要及显式 retirement_review。回执 retired=True、already_closed=True、environment_closed=False、files_deleted=False，默认 idle_asserted_by_caller=False/idle_verified=False。已退休的同摘要记录可幂等返回（文件后续删除不影响已有退休回执），不回写旧 job。外部正式路径、其他归属、未关闭/未保存、摘要变化和忙碌/未知状态拒绝；正常 working 关闭仍不自动退休，temporary 原规则保留。

### 外部工作路径的过程工程退休

`SessionManager.retire_closed_working_project(session_id, credential, project_id, *, working_path, expected_digest, close_job_id, confirm_tab_closed, confirm_process_project, review_note)` 是离线管理端入口。匹配已授权的外部 `working` 路径、当前保存 SHA-256 和原生关闭回执后，将登记移入 `retired_projects`。当前 worker 无需重启。调用和审阅要求见[外部 working_path 的管理端退休](guides/retire_closed_process_projects.md#显式外部-working_path-的管理端退休)。

## 2026-11-05：会话普通异常的受限诊断

worker 对非 ServiceError 仍返回 session_operation_failed，新增 details.diagnostics：exception_type/module、受限 message、OSError errno/winerror/filename/filename2、明确执行 stage、operation/job_id，以及每层最多 12 帧的文件/函数/行号和最多 3 层原因异常。不记录 locals、请求参数或源码正文；文本限制 4096 字符，明确截断/省略。阶段仅表示最后进入的代码边界，不证明其副作用完成或失败文件的 OS 根因。

ServiceError 原有结构与 returned_saved 放行规则保持；普通异常仍 needs_reconcile，不凭 PermissionError/磁盘未变/增加诊断自动重试、重放或提高验证等级。不回写旧 job。阶段覆盖工程恢复、History 提交、原生保存、摘要核对、登记落盘和 checkpoint 写入，供后续新回执定位。

## 2026-11-05：工程绑定的存储参数 ByRef 桥接

新增纯构建/解析契约 `cst_automation.run_parameter_bridge.prepare_run_parameter_query(project_path, result_id, *, receipt_root)` 与 `parse_run_parameter_receipt(payload, *, request)`；只接受固定正 Schematic ID，为每次请求生成独立 token/输出路径。VBA 在显式 schematic 上校验 GetProjectPathName("Project") 后调用文档所载 GetParameterCombination(resultID, names, values) 的 Variant ByRef；不猜 Python tuple/输出参数形式，不查 Current Run 0。

`cst_solver.circuit.native.read_project_run_parameters(project, result_id, *, expected_project_path, receipt_root, confirm_idle=False)` 仅在调用方明确 confirm_idle=True 且既有 project.filename 与登记路径一致时，执行一次固定生成的只读宏，核对回执 token、实际资源路径、ID、计数与有限参数值；不保存/关闭/求解/重连。circuit/build 新增显式 read_run_parameters（result_id），审计输出仍限 service.workdir；沿既有 `SessionManager.submit` / CLI submit 提交；通用 circuit 服务无可信 borrowed_project host 标志时在 app_factory 前拒绝此操作，JSON 不能伪造该标志。 会话查询要求已有 app/缓存工程句柄、未关闭登记及存活原环境；不调用可能 attach/重开标签的 Runtime.project/environment 恢复路径。此为文档/离线契约验证，native_bridge_verified=False；底层接口的 confirm_idle 由所属 worker 在检查可用的 Model3D 状态后传递，无需用户输入。

## 2026-11-05：Update 异常审计与后处理运行身份

`CircuitAPI.run_checked` 区分 update_call_state（not_called/calling/returned/raised）与 execution_returned（仅正常返回为 True），并保留 failure_stage、原始异常及磁盘/日志变化证据。Update 包装调用抛错返回 Python 不证明原生执行停止或 DE 空闲；保存策略为 deferred_until_idle，saved=False，未知写入围栏保留。异常路径不再误记为结果读取失败，不盲目保存、重跑或提高验证等级；所属会话确认空闲后独立保存，不改历史失败回执。

新增 SDK-free `cst_automation.result_identity.select_schematic_result_id(available_by_path, parameters_by_id, *, expected_parameters, requested_id=None, rtol=1e-10, atol=1e-12)`：目标曲线共同枚举的正 Schematic ID 必须和实际存储参数组合匹配。正 requested_id 只允许严格绑定本 ID，空/零别名只允许唯一匹配；拒绝缺参、非有限值、歧义和跨域，不按最大 ID、全局 last ID 或存在曲线推断当前轮。输入枚举与参数组合必须由调用方实际读取，此纯选择器不连接 CST、不验证数值或新鲜度。

`cst_solver.circuit.native.resolve_schematic_result_id(schematic, tree_paths, *, read_parameters, expected_parameters, requested_id=None, rtol=1e-10, atol=1e-12)` enumerates native target IDs and calls the explicitly verified stored-parameter reader. It does not guess the CST ByRef binding.

## 2026-11-04：电路叶任务已返回保存与未知写入分离

`CircuitAPI.run_checked` 新增 project、submitted、execution_returned、saved_digest 回执，分别记录提交意图、原生调用返回及保存后文件摘要；缺少新日志仍保持 unverified，不替代原生完成或数值验收。session 仅对 circuit/kind=solve/operation=run_task 的这一明确回执，核对同一 project_id/路径、登记摘要与当前磁盘；无弹窗失败、未知前序、启动意图且原状态 ready 时，失败 job 保留完整 outcome、execution_state=returned_saved 和 review_required，session 保持 ready。保存异常、缺回执/摘要或不一致、其他操作及已有 needs_reconcile 不自动放行；不回写历史 job，不自动 reconcile，不以 ready 自动继续依赖任务。

## 2026-11-04：正式工程的 circuit 路由

session circuit 使用同一登记 project_id/规范路径；外部正式工程还须具有匹配的 path_authorization（create/import/adopt）。只把这一文件的可信授权交给 `register_circuit_handlers(..., authorized_project_path=None)`，不接受请求参数伪造该授权。默认通用服务仍要求工程位于 workdir；所有 destination、模板源和输入文件仍按原 workdir 检查，不扩大到正式目录。
未更新的旧父日志不作为当前叶任务错误：无新日志时 completed=False、log_changed=False，历史错误单独保留；有曲线但无本轮日志仍 unverified，不用结果数量补执行证明。

## 2026-11-04：分级消息与已返回保存的求解回执

- RunContract 保留 JSON 可表达的原生消息对象；只按原生 type=INFO/WARNING/ERROR 分级，不靠正文关键词或解析历史 repr 升级证据。INFO 不单独导致失败；WARNING 保持 unverified/需审阅；ERROR 和未知类型保守 failed。messages_clean 表示完整读取且没有非 INFO 消息，queue_empty 另记真实空队列；原生完成、网格/数值和 validation_passed 不因 API 状态提升。
- `RunContract.run_and_record(..., read_prior_messages=None)` 先写审计意图以确认可用，再于提交前读取并立即持久化旧队列。`setup.run_checked(read_messages=True)` 同时使用前后读取；前读或前置记录落盘失败不提交。保留 prior_messages/state/summary/审阅标志，提交后消息不按文本相同去重；message_scope 为 post_boundary_queue 或 pending_queue_unbounded，均不宣称原生 Run ID 绑定。回溯旧 repr 记录不自动修改历史状态。
- session solve 仍将非 succeeded outcome 记为失败；若有明确执行返回回执、保存成功、登记摘要与当前磁盘一致、同工程/运行身份，且没有未知前序或弹窗失败，保留完整 outcome/save receipt，session 可保持 ready。ready 只代表会话可继续受控操作，不是警告、结果或物理验收通过。调用者须审阅失败 job，不得据 ready 自动宣称成功。缺回执、保存失败、摘要变化、未知执行或模态错误仍 needs_reconcile；已有 needs_reconcile 不自动解除。

## 2026-11-04：Qt glow 的结构识别先于正文预算

`list_dialogs` 对精确 `QtitanTitleBarGlowWindow` 增加读取前结构校验：空标题、可见/响应中、
同 PID 的 Qt QWindowIcon owner、相同且已知的进程创建时间、无原生子控件且无已知正文/按钮/进度。
匹配后保留快照，标为 decoration、blocking=False；不调用 UIA，不受共享正文预算耗尽影响。
`text_source=win32_glow_structure`、`content_read_status=not_applicable_decoration` 表明是结构证据，
`text_readable/text_complete` 保持 False，不伪造已读取正文。结构不完整或含矛盾证据仍按原路径读取，
失败保持 unknown/blocking；真正模态窗口仍独立报告。不自动关闭窗口或改变原 job/session 状态。

## 2026-11-04：原生后处理模板离线审计

- `cst_automation.result_templates.inspect_embedded_python_result_template_files(project_resources, *, metadata_path)` 只读检查显式指定的现有 `Model/DS/*.rtjson` 绑定，返回原始 metadata、metadata/module SHA-256、模块路径、静态语法/入口检查结果及错误。不导入模块、不调用 CST、不扫描/修改其他任务。metadata 不可读/结构错误或路径越界报 `ResultTemplateError`；绑定模块缺失/不可读/静态检查失败保留状态及原始错误。
- metadata 来自已有工程格式，并非已发现首次创建/设置 Post-Processing 绑定的公开 setter；原样保留设置，不推断 Active/Parametric/任务依赖。`native_binding_verified`、`automatic_update_verified`、`settings_semantics_verified` 和 `solver_verified` 始终 False。已有暂存/替换源码接口也不等于绑定完成或求解后自动执行已经验收。官方任务行为与公开签名见 [DS 原生后处理](guides/ds-native-postprocessing.md)。无新增服务操作。

## 2026-11-03：SPICE 缓存身份核验（离线回归）

- `configure_nonlinear_model` 不再要求 SPICE `GetFile()` 与 `SetFile` 路径相等。输入保持兼容；请求源快照增加字节数及可解析的 `.SUBCKT` 端口顺序。只支持唯一、简单的子电路声明；复杂语法、编码及 include/lib 依赖闭包保持 unknown。
- `readback.spice_verification` 保留 requested_source_path、native_file_reference、project_path、block_name、resolution_base、resolved_cache_path、source/cache 快照及原始错误。相对引用仅按已绑定工程文件的父目录解析，不用 cwd；缓存归属只在当前工程资源目录 `Model/DS/Block/<block_name>/` 下确认，符号链接按实际目标检查。工程资源内的其他未校准布局（含无法绑定的 sibling/numeric block 目录）保持 unknown，资源外引用为归属不符。源路径直引单独标为 source_reference，不冒充缓存归属已验证。
- 内容按批准源 SHA-256 比较（即使路径相同也检查）；端口按批准子电路声明的名称和顺序比对，模型和显式方言独立核验。内容/模型/方言/端口/缓存归属的明确不一致进入 `circuit_build_partial`，失败 readback 保留各维度证据；缓存文件不可读或声明无法解析保持 unknown，`verification_complete=False`。原生 metadata/pins 查询异常仍按已有部分失败处理，不伪造完整核验表。未知不等于通过，整体 readback_verified、saved_reopen_verified 和 solver_verified 仍为 False。
- 顶层内容核验不证明依赖闭包、接线/极性或器件仿真语义；不调用 `SetCacheFiles`，不自动重导入、保存重开或求解。核验仅在调用方授权的稳定副本上读取源和原生返回的缓存文件。无新增服务操作或隐式 SDK 加载。

## 2026-10-30：通用电路参数研究（新增，离线验证）

`CircuitAPI.run_parameter_study(spec)` 执行显式逐点序列；不是原生 Parameter Sweep 的别名。`spec` 包含 schema_version=1、name、安全名称的 parameters（scope=em/circuit、unit；可选 block/property）、points（values 完整有限数值映射）、task（name、mode=network、results=[{name,tree_path,run_id}]），可选 em（results=[{tree_path,run_id}]）。全计划预检后在当前保存工程中运行；EM 参数必须具有显式 EM 依赖，EM＋电路每点重算。仅支持同工程 self EM；无自动缓存复用或瞬态双向联合扩展。EM 放行要求指定原生数据文件指纹更新、原生 SUCCESS 和对应 EM 参数一致；通用目录/日志变化不作为替代证据。全局参数必须与原始结果元数据一致，缺失/冲突返回 unverified；block/property 别名使用属性 SI 读回，不要求出现在全局参数表。静态属性限制由 NativeAdapter 与 study 预检共享。执行入口要求显式当前 run_id=0，读取后立即固定到不可覆盖的历史快照；不接受历史编号作为新求解结果。全局参数的 unit 为调用者核对的原生单位声明，元件绑定的 unit 通过已有 API 转换并读回 SI 数值。

批次写入 `<project>/Result/DS/Studies/<name>/<batch_id>/study.json`，每点原始复数/单位/证据不可覆盖；汇总曲线写入 `Results\Studies\<name>\<batch_id>\<result>\<component>\<case_id>`。`StudyResult(batch_path)` 提供 list_cases(parameters=None)、read_curve(case_id,result_name)、compare(result_name,parameters=None,component='magnitude')、verify_project()。保存后原生读回独立于真正的关闭重开，reopen_verified 始终保持 False，待拥有会话的调用方完成重开。离线测试不证明实机运行；保存读回与真正的关闭重开分开报告。搬运时保留 .cst 及其同名结果目录，不承诺单个二进制封装全部 JSON/CSV/.sig。

服务提供 `study/run_parameter_study`（spec）；所属会话用 `circuit`、`kind=study` 和同名 settings.operation，复用原 worker 与工作流校验。原参数序列与任务入口保持兼容。

## 2026-10-28：完整电磁张量材料

`setup.create_material_full_tensor(name, epsilon_tensor, mu_tensor, *, epsilon_imag=None, mu_imag=None, epsilon_axes=((1,0,0),(0,1,0)), mu_axes=((1,0,0),(0,1,0)), color=None, colour=None)` 对齐 CST 内置 Create Full Tensor Material 宏：电磁两组完整复数3×3矩阵、每组独立 TensorAlignment2。axes 为全局坐标下两条数值正交单位向量，第三轴 U×V；输入数学虚部，统一转换为 CST 负虚部。全输入先验证，提交单个历史块，不自动保存或求解。旧 create_material_tensor 保留签名并委托新接口，将标量 epsilon 展开为对角矩阵。原生适用范围仍为四面体通用频域。

会话 `model_api` 显式支持 `create_material_full_tensor`，并在执行同批次任何调用前离线校验完整张量、轴与颜色；输入需采用 JSON 兼容形式。实际写入仍通过所属工程，原生读回与求解不由该路由认证。


## 2026-10-26：原生 HB 扫描与后处理代码接口

- `cst_solver.circuit.native` 接受已打开工程的原生 `schematic`（也可使用 CST 模板的 `calling_app`），不加载 SDK、不启动求解、不自动保存。`configure_hb_task(schematic, task_name, tones, *, diamond=False, create=False)` 配置 Spectral Lines 的基频/阶数表达式；`replace_parameter_sweep_sequences(schematic, task_name, sequences, *, enabled=None)` 显式替换已有原生 Parameter Sweep 的全部序列，保留任务及其子任务；`enabled` 可为每个新序列提供显式布尔状态，省略时保留原有调用行为。状态仅表示已提交设置，并非读回验收；原生失败可能留下部分修改。HB 频率数值沿用目标任务当前生效的频率单位（可能为局部单位），不切换单位；扫参点沿用原生参数单位，字符串表达式原样保留。调用方必须先核对单位。
- `read_spectral_component(schematic, tree_path, frequency, *, result_id, rtol=1e-10, atol=1e-8)` 按显式原生结果 ID 提取唯一匹配的复数谱线，不回退到最后一次或 run 0。`write_real_curve(schematic, tree_path, signal_file, x, y, *, title, x_label, x_unit, y_label, y_unit, values_in_db=False, replace=False)` 写入原生 Results 曲线；替换时先删除旧叶再保存 `.sig`，防止 CST 删除关联文件。数值/路径预检先于原生写入；已转为 dB 的数据禁用再次取对数。
- `cst_automation.result_templates.replace_embedded_python_result_template(template_source, project_resources, *, metadata_path, expected_sha256)` 校验已绑定 `.rtjson` 指向的现有 Python 模块并替换源码，保留绑定设置；使用旧模块 SHA-256 检测并发变化。只处理指定工程 `Model/DS` 内的现有绑定，不创建绑定、不修改元数据、不安装全局库。必须在原生工程打开、资源解包后调用，再显式原生保存、关闭重开核验；返回 `native_save_required=True`，不能把资源文件更新当作工程已保存。
- 本轮封装用离线回归验证；底层操作来自已完成的实际 HB 工程，封装本身未新增实机求解验收。详见 [代码方式配置 HB 与原生曲线](guides/native_hb_postprocessing.md)。无新增服务操作，现有运行契约与接口保持兼容。

## 2026-10-23：原生 Gyrotropic 铁氧体（仅离线验证）

- `setup.create_material_gyrotropic(name, epsilon, *, larmor_omega, gyrotropic_omega, damping, bias_direction=(0,0,1), mu_infinity=1, kappa=0, color=None, colour=None)` 创建 Normal 类型、磁 `DispModelMu "Gyrotropic"` 的饱和偏置铁氧体。采用 SI 输入模式；两个 omega 参数为 **rad/s 角频率**，从普通 Hz 转换需 `2*pi*f_hz`。材料频率刻度固定为 Hz（基本 1/s 刻度），不改变模型参数的角频率含义、不改变工程全局单位。`DispCoeff1Mu/2Mu/3Mu` 分别为 Larmor 角频率、旋磁角频率及无量纲阻尼，`DispCoeff4MuX/Y/Z` 为无量纲单位偏置方向。
- 物理参数及方向分量均接受有限实数或 CST 参数/表达式字符串，原样写入，不在 Python 中求值。常量频率、阻尼及电导率必须非负，高频相对磁导率为正；纯数值方向需为单位向量。含表达式的方向由调用方保证求值后归一化，常量范围与参数存在/单位/扫参范围需调用方负责。
- 输入完全校验后只提交一个 `Material: <name>` 历史块，不自动保存/rebuild/选择求解器/读回/求解。此模型的 T 求解器材料路线有官方瞬态示例依据；本轮接口仅离线验证，不等于实机验收。它不是任意九项张量公式，不支持时间变量 `t` 或 Tensor formula 的频率占位符 `f`：原生模型自身生成频率响应，输入表达式应引用已定义的项目参数。
- 无新增服务操作；标量色散和完整 Tensor formula 接口不变。用法、原生命令依据与边界见 `docs/guides/material_tensors.md`。
- 偏置场来源选择沿用 CST Reset 默认值，不调用来源导入或来源切换。官方 Help 没有给出 `SetMagnetostaticDepSourceField` 切换 Automatic/Homogeneous 的明确枚举；已有磁静态场源的工程须核实实际使用 Homogeneous field 后才能依赖所给方向。本轮没有把该来源模式记为已验证。

## 2026-10-23：复数磁导率张量材料（仅离线验证）

- `setup.create_material_tensor(name, epsilon, mu_tensor, *, mu_imag=None, color=None, colour=None)` 创建 `Tensor formula` 材料。`mu_tensor` 是严格的 3×3 list/tuple，元素为有限实数、Python 复数常量或 CST 实部表达式字符串。`mu_imag` 可选，为相同形状的有限实数/表达式矩阵，表示数学虚部；提供时 `mu_tensor` 不得包含复数，避免重复指定。`epsilon` 是标量实数或 CST 表达式，写入介电张量的三个对角元。
- 输入约定为 `mu = real + j*imag`；CST `TensorFormulaImag` 接收负虚部，接口自动取负。字符串原样保留（虚部仅外包取负），不经 Python 求值。`f` 为材料公式内的频率，单位始终为 Hz；项目参数应由调用方先定义，并使用一致的 SI 频率数值。离线检查不解析 CST 表达式语义或核实参数存在。
- 本机 CST 2026 Help `mergedProjects/3D/special_struct/special_struct_layer_parameters_general.htm` 明确限定 `Tensor formula` **仅用于四面体网格的通用频域求解器，不支持 T/Transient 求解器**。命令、0..2 索引和负虚部约定见 `mergedProjects/VBA_3D/special_vbalayer/special_vbalayerolayer_object.htm` 的 Tensor Formulas。接口不切换求解器；创建历史不表示求解器兼容性已实机验收。
- 完整校验后以一个 `Material: <name>` 历史块提交；不自动保存、rebuild 或求解。原有标量材料入口保持兼容。本扩展仅增加 Python 方法，无新增服务操作；`readback_verified=False`、`solver_verified=False`。

## 2026-10-21：CST Python 后处理模板暂存（仅静态检查）

- 本机 CST Studio Suite 2026 帮助确认：Design Studio 的 `Post-Processing` 任务可在每次求解后执行模板；扫参/优化会对非插值求解的参数组合执行。Python 模板是位于库根 `Result Templates/<group>/<name>.rtpy` 的单文件模块，必须实现同步顶层 `define()` 与 `evaluate()`。本地依据：`%CST_INSTALL_PATH%\Online Help\mergedProjects\DES\analysis\postprocessing\templatebasedpostprocessing.htm`、`post_processing_template_layout_python.htm`。
- `cst_automation.result_templates.validate_python_result_template(source)` 只解析语法和入口签名，不导入或执行模板。`stage_python_result_template(template_source, library_root, *, group, name)` 将 UTF-8 `.py`/`.rtpy` 源文件复制到 `library_root/Result Templates/<group>/<name>.rtpy`；拒绝不安全路径片段、缺失入口及覆盖已有文件，并返回摘要和 SHA-256。
- 静态签名检查拒绝默认参数及仅限位置参数，遵守 CST 按关键字注入入口参数的调用方式；暂存目标解析目录连接后仍须位于库根内，service 的库根也必须位于 workdir 内。
- `build / stage_postprocessing_template` 服务操作及所属会话同名 circuit/build 操作将源文件限制在服务 workdir，输出固定到 `workdir/cst_template_library/Result Templates/...`，不打开或修改 CST 工程。用户需在 CST 库设置中加入返回的 `library_root`，创建/选择 Post-Processing 任务并在模板对话框中添加该模板一次。之后由 CST 在每次相应求解后运行模板。
- CST 2026 的帮助为 `SimulationTask.Type` 列出任务类型，但没有记录通过该对象配置 Post-Processing 模板步骤的调用；本接口不伪造自动绑定能力。暂存和静态检查不证明模板能读取目标 HB 结果、CST 已绑定任务或求解后图线已更新；`native_cst_binding_required/readback_verified/solver_verified` 保留真实边界。

## 2026-10-20：通用任务与非线性配置扩展（仅离线检查）

以下为 `0.2.0.dev0` 的新增配置协议，均不自动 rebuild、运行或提高验证等级。

- `configure_transient_task` 的 `integration` 增加 `stepping=automatic/adaptive/fixed`、`method=adams/gear`、整数 `order=1..4`、带 value/unit 的 `minimum_time_step`。省略项保持原设置；仅提供 time_step 时兼容原行为，选择 fixed。automatic 与显式时间步冲突；minimum_time_step 仅用于 adaptive，且不大于最大 time_step。算法、阶数及时间步是请求配置，真实联合时钟仍由实际运行证据判定。
- `CircuitAPI.configure_task_ports(task_name, ports)` 配置已有 transient 任务的外部端口。ports 为非空映射，键为实际 ExternalPort 名称。每项 `source_type=voltage/current/none`；激励端口要求 `signal`，支持 `type=sine`（带单位 amplitude/frequency，可选 offset/delay）或 `type=import`（file、布尔 periodic，默认 False）。Voltage 可提供 resistance 数量；Current 暂不提供内阻配置。none 要求 `impedance={real: 电阻数量, imag: 可选电阻数量}`，并清除旧激励。全部输入和文件在第一次写入前检查；名称不存在、任务类型错误时不写入。
- Import 文件使用两列 CSV：SI 秒及 V/A，至少两个有限实数点，时间非负且严格递增。不在接口中隐式缩放文件。原生 Import periodic 使用小写字符串。返回文件绝对路径和配置时 SHA-256，不声称后续依赖搬运或求解身份已验证。Sine 的单位转换到已有工程单位，保留全局单位。
- `CircuitAPI.configure_nonlinear_model(block_name, settings, *, create=False)` 配置已有兼容类型块；create=True 仅创建新名称。Diode 或 SPICE `settings` 可选 `native_position: [x, y]` 显式设置原生原理图坐标，并读回实际位置；省略时保留 CST 自身默认位置。`kind=berkeley_diode` 使用 `parameters` 中的常用 SPICE 名称 IS/N/RS/CJO/TT/BV/IBV/VJ/M/XTI/AREA。IS/RS/CJO/TT/BV/IBV/VJ 为带 value/unit 的数量，其余为无量纲数值；未提供参数沿用模型自身值，不注入样例默认值。新建模型先选原生 enum 2，再写参数；已有块须能读回为兼容 Berkeley 模型，仅改提供的参数，避免重新选择 Model Type 重置其余值。最后读回值和单位；身份继续由原生参数模式标注，不伪造枚举 getter。
- `kind=spice` 要求 file、model，dialect 可选 AUTOMATIC/SPICE3/PSPICE/HSPICE。只提供文件型子电路配置，不自动生成器件模型或猜测引脚；改变模型可能改变引脚，返回前后 pins 供调用方重查连接。文件需存在且可读，返回配置时摘要和原生 file/model/filter/属性；模型名差异不做去前缀等宽松归一化。新增纯数据规范化入口位于 `cst_automation.circuit_models`、`circuit_ports`，不加载 CST。
- 上述新方法返回 requested、readback、readback_verified=False、solver_verified=False，不能完整查询的信号参数/阻抗保留 unknown。原生部分写入或读回不一致为 `circuit_build_partial`，保留请求、阶段和失败现场，不自动重试/回滚。Python 调用后显式 save。
- service 新增 `build / configure_task_ports`（task_name/ports）及 `build / configure_nonlinear_model`（block_name/settings/create）；文件输入受 service workdir 约束，在打开 CST 前检查。均在唯一 worker 配置并保存，失败沿用部分工程及审计机制。所属会话使用同名 `circuit/build` operation。原有求解入口及证据判据不变。

## Design Studio 电路扩展（0.2 开发接口，分阶段实测）

用户已批准 2026-10-19 场路联合设计及真实几何/端口预览；本轮已分阶段实测。具体通过范围和未通过项以 `docs/VALIDATION.md`、`docs/CIRCUIT_LIVE_REPORT.md` 为准。

- `cst_automation.circuit_schema.validate_circuit_spec(spec)` 返回独立、规范化的 JSON 规格；数值元件属性须附显式单位，表达式仅允许安全算术与已声明参数。
- `validate_circuit_spec(spec, *, existing=None, defer_references=False)` 默认保持完整规格校验。
  `existing` 可传入当前 `CircuitAPI.inspect()` 快照，为分阶段新增连接、探针和任务解析
  已有元件/端口及连接占用；已有对象不会被加入返回的待创建规格。已有端点须有可读且
  可连接的实际引脚，不接受猜测索引或将已占用引脚重新分配到新网。`defer_references=True`
  仅作访问 CST 前的格式检查，不认证引用存在；`CircuitAPI.apply` 和服务 configure 必须
  随后使用当前工程快照完整校验，才允许写入。已有名称冲突仍报错，不重建或删除对象。
- 电路 `inspect/list_pins` 的 `pin_name` 使用实际连接端口名，`display_pin_name`
  单独保留带标签的界面名称；通过当前原生端口名称/标签匹配 `pin_index` 与
  `port_index`，不假定两种索引一致，不猜测拆分标签。没有可靠匹配时保留不可连接。
  既有网络中的原生 `Externalport` 类型按 `ExternalPort` 识别，端点占用仍完整检查。
- `cst_automation.circuit_preview.preview_circuit(spec, output_dir)` 离线输出 SVG、连接表、参数与输入摘要，不加载 CST。
- `setup.circuit` 为惰性 `CircuitAPI`；`setup.new_circuit_project()` 创建 DS 工程。现有三维接口默认行为不变。
- `cst_solver.circuit.circuit_capabilities(probe='static', app=None)` 静态发现不加载 SDK；live 仅使用显式传入的会话。发现、离线验证、实机读回、solver 验收分别报告。
- `CircuitAPI` 提供 `inspect/list_block_types/list_pins/apply/set_properties/configure_transient_task/validate/link_em/inspect_dependencies/bundle/run_checked`；仅运行指定任务，不运行所有任务。
- `CircuitResult(path)` 选择 `get_schematic()`，读取结果必须显式指定实际树路径和 run ID；复数 CSV 分实虚列并附元数据。
- CST 2026 实测电路树路径为 `Tasks\\<task_name>\\...`；任务筛选/运行同时兼容原先离线规格的 `<task_name>\\...`，不改写返回的真实路径。结果原始数组无 Quantity 时，单位读取 SDK 的轴标签；仅明确的 S 参数树及空纵轴标签可识别为无量纲，其他缺失单位继续报错。
- `run_checked(task_name, *, mode, expected_results, reuse='never', note='')` 区分 `network` 与 `transient_cosim`，缺目标执行、模式、归属或两侧耦合证据时返回 `unverified`。未实测的证据提取不得推定成功。
- 仅在 `s-parameters` 任务的 `network`、`reuse='never'` 和空 `expected_results` 下，可指定 `result_selectors=['11','12','21','22']`；返回后从实际结果树唯一解析四条曲线，缺失或歧义时保留未验证状态，不猜路径或重跑。会话服务只允许已借用的原有工程使用此选项。
- `register_circuit_handlers(service, *, replace=False)` 显式安装路由；已有 handler 默认冲突，显式 replace 时组合旧路由。`params.workflow='circuit'` 才进入电路实现。`build` 对应 configure/configure_transient_task/configure_em_time_settings/inspect/read_results/package，`solve` 对应 run_task，`study` 对应 parameter_sequence。
- `RunService.register_workflow(workflow, handlers, *, replace=False)` 原子注册按 workflow 分流的 build/solve/study handler；显式 replace 允许与已有领域 handler 共存，未匹配 workflow 的任务仍走原 handler，不读取/覆盖其私有状态。
- 保留现有任务 kind/status；电路 `unverified` 映射服务 failed，错误 `circuit_result_unverified`；失败返回可携带 artifacts/run_identity/result_summary/saved，旧默认值不变。
- 所属会话通过 `SessionManager.submit(..., "circuit", params)` 或 CLI 提交同一 handler；SDK 操作进入原 worker。预览写文件也限制在服务工作目录。
- 错误码：`circuit_unavailable/spec_invalid/topology_invalid/mode_unsupported/dependency_missing/build_partial/result_unverified/result_read_failed`（每项完整前缀 `circuit_`）。
- 对 SDK 尚不能可靠查询/重定位的属性、依赖或任务完成状态，明确报告 unknown/unsupported，不能以缓存或空值替代。
- 二极管原生类型为 `CircuitSemi\\Diode`；保留离线阶段的 `CircuitSemiconductor\\Diode` 作为兼容输入别名，创建时转换为原生名称。列出类型不代表其非线性求解已经验收。
- CST 2026 内置 `Diode` 的 Berkeley SPICE 模型（请求枚举 2）使用原生完整参数枚举读回。`inspect` 为该块增加 `property_metadata`（实际类型和 `GetUnitForProperty` 单位）及 `model_identity`。身份仅在原生类型及十五项名称/类型完整匹配时返回 `{name: 'Berkeley SPICE', evidence: 'documented_native_property_schema'}`；这不是原生枚举 getter。`set_properties` 的 `Model Type` 返回 `{requested_enum: 2, model_identity: ...}`，不把请求值冒充读回值。其他二极管模型、缺项、额外项、重复项、类型或单位读取失败均保留 unknown/报错，不能提升运行证据等级。普通参数仍返回实际原生值。
- 同一次内置二极管属性写入总是先切换模型，再写普通参数，最后统一读回最终状态，与输入字典顺序无关。显式单位 `1` 只有在原生单位确为空时才按无量纲数值写入，不调用局部单位 setter；读单位失败不会当作无量纲。
- 原生文件型 SPICE 块的 `inspect` 另外读回 `spice_model`、`spice_filter` 及完整可枚举属性/类型/单位；模型名不可读、空模型名、枚举失败均进入 unknown。没有可读取外部文件的内嵌 SPICE 源码尚未校准，保持 unknown。外部模型文件摘要与依赖清点另记，选中模型名不代表文件搬运或器件等价已经验收。
- `run_checked` 在任务执行后重新清点外部文件依赖，与提交前的绝对路径和 SHA-256 比较；缺失、变化或无法完整清点时不得 succeeded。工程自身保存会改变二进制文件，不参与外部文件摘要比较；其项目路径和实际输入读回仍由既有执行证据检查。
- `CircuitAPI.configure_transient_task(task_name, settings, *, create=False)` 配置一个明确的瞬态任务，不执行求解。`settings` 包含 `mode`（network/transient_cosim）、带 value/unit 的 `duration`，可选 `sampling={method: simulated/manual, points: 整数}`、`integration={time_step: 数量, auto_solver: 布尔}`、`max_frequency` 数量及 `accuracy`。数值转成工程当前时间/频率单位，不改全局单位；先 `SetSweepData(0, duration, points)`，最后才设置采样方式。积分步长是请求值，返回 `internal_time_step_verified=False`；Simulated 的 points 只用于设置区间，不代表实际点数。实际采样和内部时钟仍须从运行证据确认。
- `create=True` 只创建不存在的目标名；默认仅配置已有 transient 任务，拒绝其他任务类型和名称冲突。返回实际可读任务属性与单位，输出网格点数不能完整查询时不声称全量读回已验证。部分写入失败使用 `circuit_build_partial`，清除依赖缓存并保留现场。
- 服务显式增加 `build / configure_transient_task`，参数为 `task_name/settings/create`；所属会话通过 `circuit/build` 的同名 operation 提交到原 worker。配置任务只写入保存，不自动求解，不改变 `unverified` 的服务映射。
- `setup.configure_em_time_settings(settings)` 配置当前工程三维 transient Solver 的时间步及落盘采样，不修改 DS 任务或外部链接工程。`settings` 为非空字典，可含 `stability_factor`（有限数字，`0 < factor <= 1`，拒绝布尔/字符串）和 `output_sampling`（`every_step` / `automatic`）；省略字段保持不变。稳定因子为无量纲倍数，不接收绝对时间步。两字段分别生成 `Solver.TimeStepStabilityFactor` 与 `Solver.AutomaticTimeSignalSampling False/True`，通过一次历史块提交；不 Reset、不切换求解器、不重建、不保存或求解。
- 返回 `requested/native_commands/history_submitted/scope`，其中 scope 为 `current_project_model3d`；无可靠原生 getter 时 `readback=None`、`readback_status='unsupported'`，`readback_verified/internal_time_step_verified/output_sampling_verified/solver_verified` 全为 False。成功提交历史不代表设置读回、实际时钟或每步输出已验收。参数错误在访问工程前抛 ValueError；没有 model3d 抛 `EMTimeConfigurationError(code='em_time_unavailable')`；历史提交失败为 `em_time_configuration_partial`，保留 requested/native_commands，可能部分写入，不自动回滚或重试。
- 服务新增 `build / configure_em_time_settings`，只接受上述 settings 并在打开工程前检查，经唯一 worker 调用 setup 方法并保存；部分提交失败映射 `circuit_build_partial`、保留现场审计。所属会话通过 `circuit/build` 的 `configure_em_time_settings` 传入 settings；不含 task_name，不自动提交求解。适用的 EM Solver 命令依据本机 CST 2026 官方帮助与既有脚本；本次组合封装只做离线验证。
- `bundle` 先显式保存工程；副本不包含工程根目录的会话锁 `Model.lok`。其他复制错误仍保留失败产物并报错。返回的 staging 标志不自动提升为链接搬运验收通过。
- 实机兼容修正：`set_units()` 使用 CST 2026 的 `Units.SetUnit`，不下发 `Reset/Length`；温度别名 Celsius/Kelvin/Fahrenheit 对应 degC/K/degF，电路量单位由关联 schematic 设置。`create_discrete_port` 使用明确坐标（非拾取点）及官方 `Voltage/Current` 命令；CST 无 `DiscretePort.Folder`，非空 `folder` 在提交前报错，空默认值不下发该命令。
- 运行记录保留消息原始对象；明确的 `type=INFO` 是信息，警告、错误或无法识别的非空消息仍要求审阅。电路原生完成证据须同时包含本次指定任务的新日志段、必要输入完整读回且一致、该任务保存后的当前曲线（run 0）；旧历史 run ID 不由当前执行证明。仅有旧完成日志加无关追加、读取失败的相同未知值、同秒未变化日志均不能证明新执行；真实瞬态联合模式继续要求两侧独立执行证据。
- CST 2026 的同工程离散端口瞬态联合，还须匹配三维日志中的实际任务名、新的三维求解开始/完成记录、原生 `SUCCESS` 状态，以及每个三维端口带 `[cosim <task>]` 标识的电压/电流时域曲线。曲线必须覆盖任务时长；未能校准的外部工程或端口形式继续返回未验证。run 0 始终是保存工程的当前别名，审计摘要和导出的 CSV 用于保留本次数据，不能当作不可变历史编号。
- 正数原生 run_id 也可能是同参数重算时复用/覆盖的参数状态编号。显式 ID 仅用于
  选择当前数据，固定某次执行须另存完整复数结果、原生日志、参数及工程/结果摘要；
  `result_conventions().run_id_semantics` 明确保留这一边界，不以正 ID 替代内容存证。

详细签名、规格和验收门槛见 `docs/superpowers/specs/2026-10-19-design-studio-cosimulation-design.md`。本段是扩展协议；能力实测状态以 `docs/VALIDATION.md` 为准。

状态：`0.1.0` 首发接口，见 `docs/VALIDATION.md` 的离线验证边界。此文件是 TPC/em-enclosure 实现领域适配器的接口来源；变更接口时必须同步调整兼容性说明和验证记录。

## 依赖和模块导入

- 通用包名：`cst-automation`；Python 包名：`cst_solver`、`tpc_service`、`cst_automation`。
- 核心导入：`from cst_solver import setup, Result`；数据分析：`from cst_automation.curves import contiguous_bands, find_resonances`；Touchstone 分组文本：`from cst_automation.s2p import read_s2p_groups`。
- TPC/腔体依赖 `cst-automation>=0.1,<1`。本地联调可以配置 editable path dependency；不得把机器绝对路径写进发行元数据。
- 导入 `cst_solver`、`tpc_service` 或 `cst_automation` 不启动 CST，不修改 `sys.path`，不加载 CST DLL。第一次真实 CST 调用由 `cst_solver.environment` 发现/加载本机 CST 安装库。CST 的 `cst` 模块仅随 CST Studio Suite 提供，不从 PyPI 安装。
- 可选依赖按安装需求选择 `dev`、`plot`、`screenshot`；当前发行不包含协议服务器或 SDK extra。
- 依赖方向：TPC/em-enclosure → 本包 → CST Studio Suite（仅真实 CST 操作）。本包不得 import `mesh_grid`、`topo_modeler`、`topo_templates`、`em_enclosure` 或 `tpc_toolkit`。

## 环境发现与诊断约定

发行包不携带开发机安装路径。未配置时自动发现常见安装目录；显式参数、环境变量、用户 JSON 或兼容的 `config.py` 仍按原有优先级覆盖发现结果。显式配置无效时报告错误，不静默回退到其他安装。

`python -m cst_solver doctor [--json] [--probe]` 始终输出 JSON，`--json` 是显式格式选项。`diagnose_environment()` 保留原有字段；默认离线检查若发现配置的 SDK 目录不存在、没有可发现的 SDK 或已知接口 ABI 不匹配，返回 `status="unavailable"` 并在 `errors` 中给出原因，CLI 退出码为 1。其余未经导入的状态仍为 `not_probed`，退出码 0 只表示离线检查未发现阻断项。`probe=True` 才尝试导入接口；`importable` 不证明许可、工程读回或求解可用。

## Runtime guard API

### 消息观察契约修复（2026-11-02）

`RunContract.after_submit(record, *, messages=None, error=None,
messages_state='not_read', message_source='caller')` 要求直接调用者显式声明消息观察状态。
`run_and_record(submit, *, read_messages=None, note='', message_source='callback')`
自动记录 reader 的调用/迭代状态；setup.run_checked 使用来源 sdk_pending_queue。

新增 messages_state=not_read/read/read_failed、messages_read_attempted、messages_read、
message_source、messages_read_error。messages_clean 是 bool|None：完整读取时为空/非空
对应 True/False，未读或失败为 None。默认/显式空 messages 不构成已读证据；
直接 after_submit 的 read 状态须同时提供 messages。reader 的部分迭代结果保留，读取失败为
read_failed；None 等非可迭代返回按失败报告，不补成空成功。
未读/读取失败时原 succeeded 降为 unverified（messages_not_read/messages_unreadable），
已有 failed 保持 failed。messages_read_error 的旧 record 字段仍接受并优先判读取失败。

warnings_scope=audit；native_warnings_state=unknown、native_warnings=None，
native_solver_status=unknown（当前没有原生状态 reader）。消息队列读空不证明日志无警告。
mesh_convergence/validation_passed 仍与运行契约状态独立，不由未读消息或原生返回推断。

CstBackend 在成功及失败的 result_summary.run_contract 中保留完整运行记录，失败 error.details
亦保留该记录；服务状态/落盘和所属会话查询原样传播，不增加隐式日志读取、求解或工具注册。
这是修复旧的误报成功行为；依赖 messages_clean 恒为 bool 的消费者需处理 None。

### Offline repair additions (2026-11-02)

`cst_solver.native` provides `vba_capabilities(project)`,
`execute_vba(project, code, *, target, timeout=None)`,
`circuit_probe_code(name, pin, reference=None, *, direction_inwards=True)` and
`new_net_code(component_ports)`. Targets are explicitly `model3d` or `schematic`;
no trial execution/fallback after native failure. Builders return VBA, not execution
or readback evidence. Net code uses an empty name, retains the generated name in
`GeneratedNetName`, applies topology and checks each pin's net name.

`cst_solver.host` provides `diagnose_host_session()`, `process_identity(pid)` and
`open_host_session(filename=None, *, pid=None, expected_creation_time=None)`.
The checked session entry refuses inaccessible/unknown desktops; attaching requires
PID plus creation time. It never retries or falls back to creating another DE.
Desktop accessibility does not prove IPC availability or machine idleness.
Legacy `setup` remains available; callers requiring preflight use this checked entry.

Dialog snapshots add process/owner creation identity and classification; raw
decoration snapshots remain in `list_dialogs` with `blocking=False`.
`acknowledge_known_error(snapshot, *, expected_creation_time, button)` requires
complete exact title/body and identity, rechecks them before sending a standard
Win32 button click, and returns `readback_status='required'`; it never clears a
monitor failure or claims recovery. Qt buttons without a supported click path
remain actionable diagnostics.
The initial acknowledgement policy recognizes only exact `History Error` titles
and OK/确定 buttons. Unknown titles are reported, not acknowledged.
`cst_solver.qt_structure_update.inspect(pid=..., hwnd=..., expected_creation_time=...)`
and `acknowledge(snapshot, authorization_note=...)` address the exact CST 2026
structure-update warning seen when reopening a model. The bridge compares the
fresh preview, same-process owner and single enabled OK before invoking it.
The caller then checks the original reopen operation.
A callable `DialogMonitor(pid=...)` supplies the task's target PID. Returning
`None` defers window enumeration until a PID is available. The snapshot
reports `target_pid=None` and `scope_confirmed=False` while it waits, and
the configured timeout still applies. Explicit unscoped discovery
(`pid=None`) can still report `dialog_detected` for candidate windows.
Service errors `cst_dialog_monitor_failed` and `cst_dialog_scope_unknown`
distinguish failed observation and legacy unscoped diagnostics from
`cst_step_timeout`.

`cst_solver.convergence.mesh_convergence_report(samples, *, target,
expected_frequencies, required_passes=1, max_passes=None, computation_completed=None,
warnings=())` evaluates explicit per-frequency, per-pass Delta S observations.
It preserves residuals and warnings without interpreting them as equivalent to
Delta S. Missing frequency/pass data stays unknown. It does not read native
results or configure refinement. Existing run contracts add
`mesh_convergence='unknown'` and `validation_passed=False`: solver completion
does not certify mesh convergence. No documented explicit CONTINUE selector has
been found; do not substitute ForceRecalculateOldSamples or quiet mode.

```python
from cst_solver.guards import get_guard_state, get_guard_mode, set_guard_mode
```

`cst_solver.guards` 是守卫状态/发现的稳定模块入口；`cst_solver` 包根也继续导出这些名字。`get_guard_state(owner)` 以宿主对象（通常是 `setup` 实例）隔离状态；传入 `None` 得到一次性状态。`set_guard_mode("off" | "warn" | "strict")` 设置进程级模式并返回旧模式。`GuardState`、`GuardFinding`、`CstGuardError`、`assert_gain_mode`、`require_project_file` 等公开符号见该模块的 `__all__`。`cst_solver._guards` 是实现模块，新的领域适配器应导入 `cst_solver.guards` 或包根，避免依赖下划线模块。

TPC 当前源码仍有 `cst_solver._guards` 导入；相同函数已由稳定公开模块转出。将 TPC 调用点迁至 `cst_solver.guards` 属于 TPC 仓库的后续适配，本轮不改动源 TPC。

## 曲线与 S 参数 API

### 指定缺失样点的离线计划

`cst_solver.sampling.plan_missing_samples(requested_frequencies, *, frequency_unit,
available_frequencies=None, context_verified=False)` 为仅补算指定缺失正频率生成纯数据计划，
不连接 CST、不生成/执行宏、不删除结果、不修改自适应或求解器。所有频率使用同一明确单位；
去重按精确数值，不用宽容差合并相邻点。计划推荐 force_recalculate_old_samples=False。
仅当 available 非 None 且调用方确认缓存身份有效、配置为单点且无额外自动/monitor/adaptation
采样（context_verified=True）时，给出条件性的 expected_new_frequencies；否则为 None。
available=[] 表示明确无已存点，None 表示未知。该计划不认证缓存或保证原生实际点集/顺序。

`assess_sample_execution(plan, observed_frequencies, *, log_complete, aborted)` 只核对同一次运行、
同单位的日志观测频点；不解析二进制/原生日志、不归属残差、不推断 direct accuracy。
返回频点 mismatch/incomplete/matched/unknown 及独立的 aborted 状态；即便点集匹配，
accuracy_status=not_assessed、validation_passed=False。无预期点集或日志不完整不能判匹配。
native abort 保留为 aborted；不能因频点不符把另一频率的端口残差归到请求频率。

### `cst_solver.Result`：联合枚举与自适应 Pass 曲线

```python
enumerate_result_paths(*, modeler=None) -> dict
read_adaptive_s_parameter(tree_path, *, run_id, frequency_unit=None) -> dict
read_adaptive_s_parameters(*, run_id, modeler=None, frequency_unit=None) -> dict
```

`modeler` 只能由调用方显式传入已授权、与结果工程对应的 Model3D 对象；仅调用其
`get_tree_items()`。不创建/连接/关闭设计环境，不从 setup 或全局对象寻找会话。
默认仅枚举离线 results。枚举返回 `items=[{path, sources}]`（来源为 results/modeler，
精确路径去重，保留来源顺序）、`sources` 状态、`errors` 和 `complete`；读取失败不等于空树。
本接口不验证调用方 modeler 与结果工程的身份对应关系，该核对由调用方负责。

单条读取仅接受完整 `1D Results\Adaptive Meshing\f=...\S-Parameters\S...` 路径，
要求 xlabel 为 Pass、轮次为严格递增正整数，复数 S 数据长度匹配且有限。
返回 `path`、`sources=['caller']`、显式 `run_id`、可用时的 `native_run_id`、
`axis='mesh_pass'`、原始 `xlabel`、独立数组 `passes`/`s_complex`、`parameter`、
`adaptation_frequency`（raw/value/unit/source/unit_source）和 `normalization`。
频率原始标记来自路径；不能解析时 value=None，路径未带单位且调用方未给单位时 unit=None。
不推断工程单位、不转换频率或重归一化。`normalization` 保留
`get_ref_imp_data()` 返回的原生参考阻抗数据及来源、错误；缺失为 unknown，
`wave_definition='unknown'`、`renormalized=False`，不声称完整波归一化约定已被验证。
单条路径、run 或轴/数据错误抛异常，不回退最新 run；显式 run_id=0 仍是原生当前结果别名，
此时保留 run_id=0 和可能不同的 native_run_id；非零 run 与原生 run 不一致时拒绝读取。

批量接口联合枚举后只读取自适应 S 路径，替换每条 sources 为实际枚举来源。
返回 `curves`、`enumeration`、逐路径 `errors`、`complete` 及
`matrix_completeness='not_evaluated'`。没有候选项时 status=not_found，
枚举或读取失败时 status=partial/failed，全部已发现曲线可读时 status=ok；
ok/complete 不证明端口、频率或矩阵齐全。归一化元数据缺失保留在曲线中，不丢弃复数数据。
不做轮次插值、Delta S 排名或原生收敛验收。

普通 `list_s_parameters()` 仅匹配主频率树 `1D Results\S-Parameters\S...`，
不能把 Adaptive Meshing 的 Pass 曲线名称混入普通频率曲线发现、批量读取或导出。
原有通用 `read_1D` 仍按原始轴返回数据；它不将 Pass 曲线认证为频率曲线。

### Add an installed CST result template

On an idle, saved project owned by the caller, use the installed library's category
and display name. The default destination is the MWS project's Result Templates list.

```python
app.add_builtin_result_template(
    "S-Parameters", "Touchstone Export",
    settings={"NumberOfSamples": 37, "FormatG": "RI", "ReferenceImpedance": 50},
)
```

For a schematic, specify the destination Post-Processing task and the source
S-Parameters task separately. This example creates a new task named ExportPost.
Omit `create_post_task=True` to append to an existing Post task.

```python
app.add_builtin_result_template(
    "S-Parameters", "Touchstone Export",
    post_task="ExportPost", create_post_task=True,
    settings={"TaskName": "SP", "ReferenceImpedance": 50},
)
```

CST runs the 3D step after a solver run. In DS, run the Post task after the
source SP task or include both in an ordered native sequence. Standalone Post
can consume the SP task's saved curves. The native template chooses its output
directory and filenames. In MWS, `FormatG` accepts MA/RI/DB or 0/1/2.
`Renormalize`, `UseAR`, `LimitFreqRange`, `FMin`, and `FMax` follow the native
template. DS exposes TaskName and ReferenceImpedance.

The adapter supports CST 2026.1 (20251022), the installed VBA `.rtp` library
and the v11 index / v3 settings format. It reads the template from the running
CST installation, preserves existing steps, embeds its original VBA, saves,
checks the archived resources, closes and reopens this project. Refresh any
cached project handles. The report distinguishes persistence from execution.

For other templates, `settings` accepts literal native script-setting keys;
pass `tree_references={key: native_tree_path}` for native tree references.
Supply `result_type` and `evaluation_type` when a template selects them
dynamically. Supported evaluation layouts are legacy, single_run and all_runs.
Templates whose Define dialog performs additional operations or computes settings
require the caller to supply those values; execution has been verified for
Touchstone Export. Use `result_name` to distinguish multiple instances.
Duplicate names and unknown or ambiguous library entries are rejected.

Service operation `circuit/build/add_builtin_result_template` accepts the same
arguments through the owning session CLI or `SessionManager.submit`. The owning
session worker advertises `builtin-result-template-v1` and refreshes its project
handle after registration.

### `Result.export_touchstone_sweep`

```python
Result(project_path).export_touchstone_sweep(
    output_dir, *, port_count, reference_ohm, frequency_unit,
    parameter_names=None,
)
```

对已保存 EM 参数结果离线批量导出。通过 `S1,1` 结果项枚举正 Run ID，逐点读取
所有 `Sij` 复数曲线及 `get_parameter_combination(run_id)`，生成
`run_<id>.sNp`、`manifest.json` 和逐文件 SHA-256。`parameter_names` 可列出
必需参数轴；轴、Run ID、矩阵项、频率单位或参数读回不完整时整批拒绝。导出目录
必须尚不存在，且所有输出在完整预检后一次发布。

调用方必须明确声明 `port_count`、`frequency_unit`（`Hz/kHz/MHz/GHz/THz`）和
`reference_ohm`。导出保留原始复数 S 值，不做重归一化；参考阻抗必须与原生 S
结果的实际归一化相同。此接口读取已有结果，不配置/启动 EM 扫参、不求解、不连接
DE、不替代工作流门禁；Run ID 和参数组合属于原生结果身份，manifest 不证明求解
成功、收敛、物理质量或保存/重开持久性。

### `cst_automation.curves`

```python
contiguous_bands(
    freqs: Sequence[float], values: Sequence[float], *,
    threshold_db: float, criterion: str = "below",
    max_gap_ghz: Optional[float] = None,
) -> List[Dict[str, Any]]

find_resonances(
    freqs: Sequence[float], values: Sequence[float], *,
    kind: str = "min", min_prominence_db: float = 0.0,
    band: Optional[Tuple[float, float]] = None,
) -> List[Dict[str, Any]]

match_resonances(first, second, *, tolerance_ghz=None, name='') -> Dict[str, Any]
resonance_criterion(first, second, *, limit_ghz=1.0, tolerance_ghz=None,
                    name='') -> Dict[str, Any]
```

保持来源 `tpc_toolkit.curves` 的实际签名和返回结构（实现迁移后由 introspection 与兼容测试固化）：频率单位 GHz；输入曲线为 dB；连续合格点按采样索引分段，可选最大频率间隔；谐振用三点局部极值及 prominence，不插值。输入长度不一致、非法 criterion/kind 等继续抛 `ValueError`。唯一规则实现位于本模块；`analysis` 和 `recipes` 复用其判据，不另写算法。

### `cst_automation.s2p`

```python
read_s2p_groups(filepath) -> tuple[numpy.ndarray, numpy.ndarray]
filter_by_frequency(data, freq_range, atol=1e-6)
filter_parameters_by_condition(data, param_strings, freq_range, threshold,
                               comparison='less', mode='any')
find_param_indices(original_params, selected_params)
```

逐字迁移原函数（以签名检查为准），保持分组文本解析、NumPy 数组返回、标签与异常行为。Touchstone 的其他格式/复数网络矩阵不在此函数承诺范围内。

## 对话持久会话（显式启用，2026-10-27）

`tpc_service.sessions.SessionManager(root, *, backend="cst")` 是本机文件队列管理器。
每会话一个独立常驻 worker 进程，所有 SDK 调用在该进程主线程执行；管理器客户端
可退出，任务和 DE 保留。root 必须是显式已授权绝对目录，不使用 cwd 推导会话位置。
backend 可显式为 fake（测试边界，不证明 CST 行为）。

方法：`ensure(binding, request_id)` 分配绑定不启动 DE；`status(session_id, credential)`、
`submit(session_id, credential, request_id, operation, params=None, operation_id=None)`、
`job(session_id, credential, job_id)`、`resume(session_id, credential)`、
`close(session_id, credential, request_id)`。submit 返回持久 job 记录；同 request_id
同载荷返回原记录，不同载荷报 request_id_conflict。operation_id 标识阶段，阶段重复
提交复用既有任务而不执行第二次；变更载荷须使用新阶段 ID。

绑定首次分配的 `(binding, request_id)` 是恢复引用的一部分，重复 ensure 返回同一凭据；
不能在不同对话共享这两个值。凭据不写入公共任务和状态。没有宿主可信 thread ID
时仅保证会话路由，不能认证真实聊天身份。工作目录须是当前用户信任的本机目录，
不提供跨用户恶意进程隔离。文件队列不执行任意 Python 或 shell，只接受显式操作。

操作：`start`、`create_project`、`import_project`、`inspect`、`history`、`set_parameters`、
`solve`、`circuit`、`close`。写入工程要求显式 project_id；history 要求 stage_id、
name、vba、preview_digest（与实际 VBA SHA256 相符，调用前须完成人工预览审阅）。
该摘要证明输入对应关系，不冒充用户审批凭证。恢复不重新复制或重放未知副作用。
create_project 支持 MWS/DS；import 默认复制到本会话独立工程目录，不支持跨会话就地写入。
`circuit` 接受 kind 和原有 circuit handler params；借用同一 app，finally 不关闭 DE。
失败或进程丢失后的未知执行进入 needs_reconcile；未证实空闲的存活 DE 仅允许诊断。
`resume` 仅恢复 worker/精确连接；不会自动重放原 running 任务。关闭前已接收的队列
按序完成；新写入被拒绝，关闭失败保持 close_failed。客户端断线不关闭环境。

Python `SessionManager` 与 `python -m tpc_service.sessions` CLI 共用上述方法。
CLI 显式指定 `--root ABSOLUTE_PATH --reference ABS_REFERENCE`；Python 显式携带
session_id/credential，不设置全局当前会话。临时 `RunService` 不得接管已属于
持久会话的工程。SDK 对象不进入队列/JSON。

原生常驻和 PID 重连测试使用空环境；未据此承诺几何或 solver 已通过。

人工核对入口：`reconcile(session_id, credential, review_note, project_digests, *,
confirm_idle=None, environment_identity=None, confirm_no_environment=False, abandon_projects=None, resolve_job_ids=None)`。只在
needs_reconcile/close_failed 且无 running 或 queued 任务时可用。调用前核对现场并遵循用户已明确授权的范围；
提供全部工程当前 SHA256。系统核对队列，有活 DE 时由原 worker 检查打开的标签和求解状态，只把指定任务标为 resolved，不将其
升级成 succeeded。DE 创建回执丢失时须人工给出完整进程身份，或明确确认无环境存活。
任何已被另一活动会话记录的 DE 身份都拒绝接管；环境身份赋值由根目录锁串行化。
首次工程未落盘时，可显式 abandon_projects 放弃不存在且未确认保存的工程意图，
不得因此删除已有文件。关闭意图独立存储，不能解除前驱未知状态的写入屏障。
恢复日志记录这是 human_reviewed，readback_verified/solver_verified 仍为 False。
Python `SessionManager.reconcile` 与 CLI `reconcile --review-file ABS.json` 共用此检查；既有授权不替代现场核对。

## `tpc_service` 生命周期与状态

`RunService(workdir, backend=None, *, clock=None, recover=True, autostart=True)` 创建运行服务。默认 backend 是惰性加载 CST 的 `CstBackend`；离线使用必须显式传入 `FakeBackend` 或自定义 backend。worker 单线程串行执行。服务重启时 queued/running 记录标记 interrupted，不自动重跑；排队任务可取消为 interrupted，运行中的 CST 不承诺可取消。`close_project` 只关闭服务拥有的会话。产物必须受限在服务 workdir 中。

```python
service.register_handler(
    kind: str,
    handler: DomainHandler,
    *,
    replace: bool = False,
) -> None

class DomainHandler(Protocol):
    def __call__(
        self,
        *,
        project: Mapping[str, Any],
        params: Mapping[str, Any],
        job: Mapping[str, Any],
        backend: Backend,
    ) -> Mapping[str, Any]: ...
```

`kind` 是 `RunService.submit` 已接受的操作之一：`build`、`solve`、`study`。handler 在调用 `submit` 前注册；它会在唯一 worker 线程同步执行，不能自行并行启动 CST、不能把 session 放进返回值/任务 JSON。`project`/`params`/`job` 是本次调用的只读快照；不得修改它们并假定改动会持久化。`backend` 提供通用 CST 操作能力，领域包可调用其公开方法，不应访问服务私有状态。handler 结果字段与 backend 一致：`ok`、`error`、`log`、`artifacts`、`run_identity`、`result_summary`；有项目保存/求解的操作必须返回 `saved: True` 才可成功。

- 重复注册默认抛 `ServiceError(code="domain_handler_exists")`；显式 `replace=True` 替换同 kind handler。handler 注册仅在当前 `RunService` 实例生命周期有效，不写入磁盘。
- 服务调用每个任务时先查对应领域 handler，再调用 backend 内置同名方法。通用 `CstBackend.build` 与 `study` 不内置领域实现；找不到 handler 返回 `domain_handler_missing`，details 含 `kind`、可操作提示和调用 `register_handler` 的说明。通用 `CstBackend.solve` 接受已有工程并调用 CST，不依赖拓扑结果读回器。
- 传入未知 kind 时由 `submit` 抛 `ServiceError(code="unknown_job_kind")`。
- handler 抛出的异常由服务捕获并记为 `backend_failed`，保留异常类型/文本；handler 可返回 `fail_result(...)` 表达可诊断业务错误。

### 服务稳定方法签名

```python
submit(kind, *, project_id=None, project_path=None, params=None,
       request_id=None, copy=True, overwrite=False, note="") -> dict
get(job_id) -> dict
list_jobs(*, status=None, kind=None) -> list[dict]
wait(job_id, timeout=None) -> dict
logs(job_id) -> list[str]
artifacts(job_id) -> list[dict]
result(job_id) -> dict
open_project(path, *, copy=True, overwrite=False, project_id=None,
             session=None, session_owned=False, note="") -> dict
projects() -> dict
close_project(project_id, *, save=True) -> dict
cancel(job_id) -> dict
shutdown(*, wait=True, timeout=None) -> None
describe() -> dict
```

工程可用 `project_id` 或 `project_path` 指定，提交返回 queued 记录。`wait` 返回当前终态/状态快照；超时返回仍在运行的记录，不等于任务失败。重复 `request_id` 返回既有任务，不重复执行。`get`/`result` 输出保留状态、错误、产物、执行身份和弹窗诊断。完整字段和错误码保持 `tpc_service` 代码文档与测试为准。

## Fake backend 与 handler 示例

```python
from tpc_service import RunService
from tpc_service.backends.fake import FakeBackend
from tpc_service.backends.base import ok_result

service = RunService("./work/offline", backend=FakeBackend())

def offline_build(*, project, params, job, backend):
    return ok_result(saved=True, log=[f"accepted {job['job_id']}"],
                     result_summary={"mode": "offline-example"})

service.register_handler("build", offline_build)
# 提交后由 FakeBackend 支持的异步服务生命周期处理任务。
```

此例只说明 handler 调用协议，不证明 CST 安装、几何读回或求解成功。真实领域 handler 必须用安装的 `cst-automation` API 并单独记录 offline、readback、solver 证据。

FakeBackend 的 `solve` 结果保留请求的 `run_id`（默认 0），用于验证身份字段的传递；`run_token` 仍带 `fake-` 前缀，产物仍为合成数据。

## 领域服务扩展入口

领域包在自身入口显式调用 `RunService.register_handler` 或 `register_workflow`，
复用前述任务协议；不向通用库隐式导入领域实现。所属工程仍经原 `SessionManager`
与 worker 执行，保留工作流、所有权和请求身份检查。公共 Python API 提供业务实现，
离线发现与技能说明其用法；不存在第二套工具协议业务实现。

旧工具名逐项对应见[迁移表](guides/mcp-migration.md)。错误沿公共结构化 envelope，
大数组与报告写入产物并返回路径。客户端配置和存活 worker 不随库更新自动改变。

## 兼容与版本策略

- 历史：首个拆分版 `0.1.x` 曾保留 `cst_solver`、`tpc_service`、`cst_mcp` 导入名，以及源 `curves/s2p` 的函数行为。Issue #4 明确移除协议包；当前替代接口见[迁移表](guides/mcp-migration.md)。
- `0.x` 的跨包协议变更按次要版本明确记录；`1.x` 承诺稳定公共 API。新增/移除 handler kind、任务状态、错误码字段或工具扩展行为需更新此文档和测试。
- TPC 提供的 `tpc_toolkit.curves` 与 `.s2p` 延迟兼容入口由 TPC 维护，本仓库不分发旧 `tpc_toolkit`。


## Exact Qt abort confirmation (0.3.69)

`cst_automation.design_state.DesignState(path)` is a project-owned SQLite journal,
not a CST execution or qualification gate. `register_project(project_id, cst_path,
topology_digest)` fixes the working path per topology; `begin_attempt(project_id,
candidate_id, attempt_id, inputs)` stores immutable JSON inputs and stage-specific
content identities; `reserve(attempt_id, stage, request_id)` atomically reserves a
single stage without submitting a task; `finish(attempt_id, stage, request_id,
status, receipt)` records one terminal result. `snapshot(attempt_id)` returns the
authoritative record. Duplicate matching reservations return the existing state;
different request IDs cannot replace an active or terminal request. Failed records
are retained; retry requires a new attempt. This journal cannot establish native
idle or solver success and never permits a CST/ADS operation by itself.

Inputs must have exactly `geometry`, `em`, `static_sp`, `ads_hb`, `analysis` JSON
objects. Each stage digest includes its own object and upstream dependencies:
EM=geometry+em; static SP=EM+static_sp; ADS HB=EM+ads_hb; analysis=all four
and analysis. Callers must include all relevant model, source, port and file hashes
in those objects and verify content independently. Archive files are owned and
written by project adapters; receipts store their identities, not full directories.

`cst_automation.workflow_resume.missing_cases(expected, receipts, basis)` is an
offline planning helper. Expected case IDs must be unique nonempty strings;
receipts map case IDs to `{basis, status, artifact_sha256}`. Only `complete`
receipts with the exact supplied basis and a lowercase SHA256 are candidates for
reuse; all missing, failed or stale cases are returned. This does not verify file
bytes, solver completion, authorization, or submit work. The project adapter must
independently verify artifact content and native execution before reusing results.

`cst_solver.qt_abort_dialog.inspect(pid=..., hwnd=..., expected_creation_time=...)`
reads one owned window through bounded Windows UIA. `confirm_yes(snapshot,
authorization_note=..., confirm_stop=True, source_job_id=...)` only invokes Yes
for the exact CST 2026 abort question. It requires a fresh complete snapshot,
PID/creation/HWND/runtime identity, same-process owner, Qt683QWindow class,
exact full body and exactly enabled Yes/No/Cancel buttons with unique runtime IDs.
The action process rereads and compares all these fields before invocation.
No automatic answering, stop request, job replay, DE/worker launch or session
state mutation is performed. source_job_id is caller-supplied audit context,
not proof of native dialog/job binding. action_requested does not prove original
abort return, stopped solver or DS idle. Timeout leaves outcome unknown; inspect
the original request/job and dialogs before any retry. Only offline tests exist.

## Session native inspection without history

Session `inspect` accepts opt-in `native_readback: true`, with optional bounded
`parameter_names`, `solid_names`, and `sample_points` (id, solid, xyz `point`).
Since 0.3.66, `discrete_port_ids` is an optional list of 1–1000 unique positive
32-bit integer IDs (booleans excluded). It requires native_readback and worker
capability `discrete-port-readback-v1`; unsupported live workers are not restarted.
The public owning-app reader `cst_solver.simulation.discrete_ports.read_discrete_ports`
uses only Port.GetType and DiscretePort.GetCoordinates/GetProperties/GetLength.
It validates the whole request before native access and returns an ID-keyed map,
with raw tuples as JSON lists plus named coordinates/properties/length. Coordinates,
radius and length are in project geometry units; impedance is in ohms. Current and
voltage retain native values; inactive properties are not interpreted by port type.
False success flags, malformed/nonfinite data, unknown types and negative length
reject the batch. No default 50-ohm value, cache generation, save or mesh fallback.
Inspection puts the result in native_readback.discrete_ports; failure records an
error and no partial port map. These reads do not certify mesh length, contact,
face-port shape, source direction, modal impedance or solver validity.
Omitted name lists enumerate the current model (at most 10000 entries per list).
Parameters (value and expression), solid material assignments, volumes and point
tests use native queries on the owning worker, without history, rebuild or save.
Volumes and coordinates use the project's geometry units. Query failures remain
explicit in `native_readback.errors` and set `readback_verified=false`; successful
queries certify only these reads, never geometry acceptance or solver success.
Fake sessions return `native_executed=false`, never native verification. Unsupported
inspection options, including the previously documented but unimplemented
`captures`, are rejected before queueing; image export remains a separate API.

### Project reuse and tab lifetime

`create_project` / `import_project` accept `lifetime="working"` (default) or
`"temporary"`. Reusing an existing project ID fails before queueing; importing
the same source again requires a nonempty `copy_reason` (independent topology,
reference or an explicitly needed relocation check). Queued intents participate
in this check. A source matching a registered working path is also a duplicate.
Ordinary parameter/solver/material changes and scan corners reuse the original
project ID. A different filename alone does not establish a different topology.

New session operation `close_project(project_id)` saves and closes only the
registered tab, retaining its file, digest, record, worker and DE. Its receipt
reports `tab_closed`, `saved` and `environment_closed=false`. Repeating it on a
closed tab does not reopen it. Later explicit operations can reopen that same
saved path; worker recovery skips intentionally closed tabs. Errors do not
discard handles or mark a failed close successful. Temporary checks must submit
this operation on completion; it is separate from closing the whole session.
The owning session accepts this explicit operation through Python or CLI.
Native close is confirmed by listing open paths. Closed temporary projects move
from `projects` to `retired_projects`, retaining their path and saved digest as
audit records; reconciliation no longer requires those temporary files. Their
project IDs cannot be reused, and repeated close is idempotent. No file is deleted
by this operation. Working projects remain registered and can be reopened.

`setup.add_sweep_parameter_arbitrary_points(seq_name, param_name, points)` accepts
a nonempty bounded list of finite numbers and emits official
`AddParameter_ArbitraryPoints`; it only configures and never starts a solve.
`setup.configure_discrete_sweep(sequence_name, parameters, replace_all=False)`
validates all axes before one history submission. `parameters` maps names to
point lists. Explicit `replace_all=True` deletes old sequences before defining
the requested sweep. Session `configure_sweep` carries these three fields plus
`project_id` and stable `stage_id`; retries deduplicate by stage. No solve is
started. Use the existing owning-session operation through Python or CLI.


## 2026-10-28：周期稳态射击法配置（仅离线验证）

- `CircuitAPI.configure_steady_state_task(task_name, settings, *, create=False)` 将明确的
  transient 任务配置为 `cst - steady state`，不保存、不调用 Update、不改变源、连接、
  积分设置或单位。`create=True` 只创建不存在的名称。它是 transient shooting，
  不表示支持 Circuit Envelope 或泵浦 HB 小信号线性化。
- `settings` 仅含 `automatic_period`（布尔）、`period`（正的 value/unit 时间数量）和
  可选 `tolerance`（有限实数，0 < tolerance < 1，拒绝布尔）。提供 period 时默认手动，
  否则默认自动检测；自动检测不允许同时提供 period，手动检测必须提供 period。
  省略 tolerance 时保留原生已有容差。手动周期按目标任务当前生效的时间单位换算，
  已有局部单位优先，不修改全局单位；新任务采用全局时间单位并校验创建后读回。
- 返回原生属性与单位读回、请求的 SI 周期及未验证字段。配置读回不证明激励具有共同
  周期、射击法收敛、实际积分步长或性能提速。端口周期波形、宽带时域宏模型、被动性、
  延迟及谱提取须在实际工程中独立核验。先完成普通瞬态/源设置再调用此接口；后续
  configure_transient_task 会按其显式模式重新选择普通或联合瞬态求解器。
- 服务显式注册 `build / configure_steady_state_task`；所属会话通过同名 circuit/build
  operation 提交，参数 `task_name/settings/create`。沿用串行 worker、
  保存、部分失败审计；非法输入必须在打开 SDK 前拒绝。未新增运行模式或改变运行证据。


## 2026-10-28: Session parameter descriptions

`set_parameters` accepts optional `expressions: {name: description}`. Keys must be a subset of `values`; values are UTF-8 strings. The worker calls existing `app.para(name, value, expression=description)`, preserving formulas in `values`. Fake backend stores descriptions separately; neither path certifies native readback.


## 2026-10-28: Typed session modeling API

`model_api` takes explicit project_id, stage_id, calls (method/args/kwargs) and a SHA256 preview_digest of canonical JSON calls (sort_keys=True, ensure_ascii=False). Only the static whitelist in sessions/model_api.py is callable; all signatures are bound before the first mutation. No scripts, eval, dynamic imports, solver run, file open/close or arbitrary attributes. Methods execute on the original session-owned app. Native stages rebuild and save through the usual checkpoint. Fake stages only record calls. This routing does not itself certify geometry or results.

`model_api` also accepts the existing `setup.para(name, value, log_flag=0, expression='')`
method for reviewed initial parameter creation in a modeling stage. It requires
`log_flag=0`; the session performs the stage rebuild after the complete call batch.
The name, finite numeric/CST-expression value and optional description are preflighted
before any batch call. This does not add an execution route for a native EM parameter sweep.

Added setup.new_curve(name), set_wcs_basis(origin, normal, u_vector), activate_global_wcs(), configure_fem_solver(accuracy='1e-6', mesh_adaption=True). They submit focused history through the owning API; no solve. ExtrudeCurve now preserves the exact requested name; parameter sweep helpers omit unsupported Reset.


## Explicit schematic macro domain in persistent sessions

The existing `history` operation accepts `domain="schematic"` to execute a reviewed, bounded VBA statement body through the owned project schematic `execute_vba_code`. The default domain remains `model3d` and uses 3D add-to-history. Schematic execution is journaled and saved, but is not added to the 3D replay history and does not rebuild unrelated 3D geometry. Stage identifiers, SHA256 preview binding, project ownership and failure/recovery rules remain mandatory. It does not certify solver or source equivalence. No active-window routing or fallback between domains is permitted.


`reload_project` is a persistent-session operation for explicitly approved baseline recovery. It requires project_id and expected_digest matching the human-reviewed last_resolution and current saved file. It discards only that owned project tab without saving its unsaved state, reopens the same file in the same DE, and resets that project handle. It does not copy, rebuild or run a solver.

## Native linear, logarithmic and discrete parameter sweeps

`setup.add_sweep_parameter_samples(seq_name, param_name, lower_bound, upper_bound,
num_steps, logarithmic=False)` now exposes CST's native logarithmic flag. The
existing five-argument call remains linear. `num_steps` is the number of samples,
including endpoints, not the number of intervals. Bounds are finite numbers with
`lower_bound < upper_bound`; logarithmic bounds must both be positive. Sample
counts are integers in [2, 10000]. Configuration never invokes Start.

`setup.configure_sweep(sequence_name, parameters, replace_all=False)` accepts a
mapping of parameter names to either numeric point lists or range descriptors
`{"mode": "linear" | "logarithmic", "start": number, "stop": number, "samples": int}`.
All axes are checked before submitting one native history entry. It emits
`AddParameter_Samples` for ranges, retaining their native GUI sampling mode;
point lists emit `AddParameter_ArbitraryPoints`. Axes in the same sequence form
the Cartesian product. `configure_discrete_sweep` retains its point-list-only
contract. Session `configure_sweep` accepts the same mixed mapping without
changing its operation name, stage deduplication, or configuration-only scope.

The session `model_api` route also accepts the already implemented basic-shape
methods `create_brick`, `cylinder`, `create_cylinder`, `create_sphere`,
`create_cone`, and `create_torus`, plus the configuration-only sweep methods.
This extends explicit routing; it does not enable arbitrary Python or solving.

### Sweep configuration bounds and combination semantics

Mixed and discrete configurations accept at most 100 axes and 10000 samples per
axis, and at most 1000000 Cartesian cases per sequence. Sequence names cannot
contain control characters or double quotes. A native sequence evaluates all
combinations; simultaneous/zipped axes are not supported by this contract.
Independent sequences are separate experiments, not another Cartesian axis.
Validation completes before any DeleteAllSequences or AddSequence command.
The legacy low-level `add_sweep_parameter_samples` additionally accepts finite
decimal/scientific numeric strings for bounds; arbitrary expressions remain
unsupported. Mixed `configure_sweep` bounds stay numeric and reject strings.

## Typed frequency-domain sampling and tetrahedral mesh configuration

`setup.configure_fd_frequency(settings)` accepts a sparse mapping:
`sampling_intervals` is a list of `{start, stop, spacing, samples}` with optional
boolean `adaptation` (default False) and spacing
`automatic|linear|logarithmic|single` and `samples=None` only for automatic.
For automatic, linear and logarithmic intervals, set either or both required
`start` (From) and `stop` (To) fields to Python `None` (JSON `null`) or `""`
to inherit that limit of the model frequency range. Receipts normalize blanks
to `None`. CST receives literal empty arguments through `FDSolver.AddSampleInterval`.
Numeric zero remains explicit. Both numeric limits must be ordered. With a
blank, check the effective range after each parameter change. Single rows
still require equal positive numeric limits and one sample. The session
`model_api` checks `fd-inherit-model-band-v1` for blanks at submission and execution.

For a reviewed replacement of the sampling table, with existing project
parameters and tetrahedral mesh adaptation enabled, configure once:

```python
app.set_frequency_range("fmin", "fmax")
app.configure_fd_frequency({
    "replace_intervals": True,
    "sampling_intervals": [
        {"start": None, "stop": None, "spacing": "automatic", "samples": 1, "adaptation": True},
        {"start": None, "stop": None, "spacing": "automatic", "samples": None, "adaptation": False},
    ],
})
```

Switch bands by updating the two model parameters together. Check any fixed
monitor or adaptation frequencies separately. The sampling settings do not
enable mesh adaptation or independently verify the effective frequency range.

`adaptation_frequencies` is a list of positive single-frequency adaptation
points. Optional `output_samples` (strict integer 3..2147483647; booleans,
floats and strings rejected), `output_spacing`
(`automatic|linear|logarithmic|log_linear`), `sweep_error` (0,1],
`sweep_minimum_samples`, `sweep_error_checks` (positive integers), and
`stop_sweep_if_converged` (boolean) control broadband sampling independently.
Sample intervals append to existing ones; this sparse operation does not clear
inherited intervals. Explicit `replace_intervals=True` resets sample intervals
before adding the supplied rows; it requires at least one interval/adaptation
point. Inspect existing settings before choosing append or replacement.
Frequencies use the current project frequency unit. `output_spacing` controls
the shared adaptive-sweep/result-data frequency-axis mode in CST; it is not an
independent output-only setting. An automatic interval starting at zero does
not establish an actual DC solve; native omission/remapping is reported.
Automatic-interval adaptation is supported when explicitly requested; selection
depends on electrical size and expected mesh cost, not a universal ban. Large
problems normally keep automatic adaptation off and use a few explicit points.

`setup.configure_tetrahedral_mesh(settings)` accepts sparse positive
`steps_per_wavelength`, `minimum_steps`, boolean `material_refinement`,
`local_solids=[{solid: "component:name", max_step: positive number}]`, and
`adaptation={enabled, min_passes, max_passes, max_delta_s, delta_s_checks,
refinement_percentage, singular_edge_refinement, snap_to_geometry, refinement_type}`.
`singular_edge_refinement` is a strict integer in [0,3] (not bool), and requires
explicit `refinement_type="automatic"` in the same request. This emits
`MeshAdaption3D.RefinementType "Automatic"` before the level; no inherited mode is assumed.
Only `automatic` is currently supported by this optional refinement_type field.
`snap_to_geometry` is a strict boolean, independently optional. These controls
target `MeshAdaption3D.SetType "HighFrequencyTet"`; they do not enable adaptation
unless `enabled=true` is also supplied. Omitted values are preserved.
Singular-edge refinement may exceed RefThetaFactor/linear mesh-growth limits.
Neither control is a low-quality optimization iteration budget or convergence proof.
Native readback remains unsupported. Session requests containing these fields require
`hf-tet-adaptation-controls-v1`, including mixed batches; old live workers are refused
before queueing/launch. The existing service and owning-session model_api route carry the same schema.
Adaptation values are optional; passes/checks are
positive integers, max_delta_s is in (0,1], refinement_percentage in (0,100].
Sizes use current project geometry units. Keys outside these schemas fail
before history submission. These calls use documented tetrahedral commands,
not hexahedral LinesPerWavelength or speculative MeshShapes region commands.

Both APIs validate the entire request before submitting history. They do not
reset, choose a solver, rebuild, save or solve. Return values record requested
settings/history submission with readback_verified and solver_verified False.
No cross-case mesh/solution reuse switch is promised. Session `model_api`
explicitly registers both configuration methods; Python and CLI use that existing route.

Tetrahedral global `steps_per_wavelength`, `minimum_steps`, and material refinement
currently submit legacy `Mesh` setters: the receipt reports
`global_controls_backend="legacy_mesh"` and an explicit warning. This does not
establish effectiveness on a modern active HF Tet mesh-settings group.
`active_mesh_settings_group=None` records the missing native group readback;
local-only/adaptation-only calls report global_controls_backend=None. Local
solid limits use `Solid.SetMeshStepwidthTet`; adaptation uses FDSolver and
MeshAdaption3D. Those paths are separate. Global/local MeshSettings keys vary
by mesh type, group and item type; do not infer a new mesh size from a history
setter or an unchanged initial cell count. Native effective settings and mesh
generation remain separate acceptance evidence.

### Frequency-domain CPU parallelization

`setup.configure_fd_parallelization(settings)` configures CPU parallelization on
the current `FDSolver`, independently of transient `Solver` and Design Studio HB.
Its nonempty sparse mapping accepts `enabled` (boolean), `threads` (positive
integer CPU thread count) and `cpu_devices` (positive integer CPU socket count).
Omitted fields are preserved; specifying a thread limit alone does not enable
parallelization. No thread count or hardware topology is inferred. It uses the
documented `UseParallelization`, `MaxCPUs`, `MaximumNumberOfCPUDevices` setters;
there is no reset, solver selection, GPU change, rebuild, save or solve.
Session `model_api` explicitly routes/preflights the method and returns its
configuration receipt. Settings readback is unsupported: actual_threads is None,
cpu_parallelization_verified/readback_verified/solver_verified stay False. Check
actual threads in the native run log. Native history failure preserves partial
evidence via `FDomainConfigurationError`, with no automatic retry.

### Modeling audit corrections and explicit session coverage

`boundary` now sends each xmin/xmax, ymin/ymax and zmin/zmax value to the
matching native face (previously reversed). `create_hexagonal_prism` preserves
the requested curve group. `create_torus` keeps the documented centerline/tube
major/minor radii and converts them to native OuterRadius=major+minor and
InnerRadius=major-minor, including parameter expressions. Existing scripts
that compensated for the former incorrect mapping must remove that workaround.

Session `model_api` additionally registers basic prisms/wires, curve creation
and extrusion, boolean intersection/insertion, transforms, picks, WCS changes,
custom/tensor materials, explicit waveguide/discrete/lumped ports and monitors.
The maintained whitelist remains in `tpc_service/sessions/model_api.py`; SDK
lifecycle, arbitrary property setters, filesystem import/export and solving
remain separate operations. Signatures are checked for the full batch; new
frequency, tetrahedral-mesh and sweep settings also get pure payload preflight
before any call executes. `stage_id` is the default operation identity for
`model_api`, so a new request ID cannot accidentally replay the same stage.

`setup.delete_solid(name, component="component1")` and
`setup.delete_curve_item(name, curve="curve1")` delete only the named object,
using documented Solid.Delete and Curve.DeleteCurveItem commands. Names are
nonempty local names without colon, control characters or quotes; group names
are separate. Neither API clears the model or starts solving. Both are explicit
reviewed-geometry session methods. `model_api.configuration_receipts` retains
the typed frequency/mesh return receipts; their unverified flags remain False.
`scale(name,factor,center=None,component="component1")` emits the requested
native ScaleFactor for a numeric/symbolic scalar or three-component vector;
the prior implementation omitted the factor entirely. Input is validated before
history submission. Offline command tests do not certify native geometry.
`mirror(...,object="Port")` uses native port names without component prefixes
and AutoDestination=False. Integer port IDs normalize to "Port N"; shape
mirroring retains its component-qualified names. This corrects the old shape
rules incorrectly applied to ports.
Executing session `model_api` geometry calls require the integer `log_flag=1`
before any batch mutation. Initial `para` calls are the explicit exception and
require `log_flag=0`; after workflow binding, use `set_parameters` instead.
Code-generation-only calls cannot produce a successful modeled-stage receipt.
## HB post-processing configuration evidence

`cst_solver.circuit.native.configure_hb_postprocessing_chain(schematic,
parent_task, hb_task, post_task, *, create=False)` configures an existing native
Parameter Sweep and Spectral Lines child, optionally creates a new `template`
child, enables all three and moves HB immediately before Post at the end of
the parent's task list. Both child names must be full paths directly under
the parent. Creation refuses name conflicts; update refuses absent/wrong-type
tasks. This does not bind any result template, save, rebuild or solve.
`inspect_hb_postprocessing_chain(...)` reads native types, enabled flags,
task folders and the actual Results-tree sibling order. Task-chain readback
is distinct from result-template registration and saved/reopened evidence.

`cst_automation.result_templates.inspect_embedded_python_result_template(
project_resources, *, metadata_path, expected_settings, expected_sha256=None)`
checks one explicit existing local-copy module, metadata settings and its
Summary.rpp registration entry. It never executes code or edits files.
`resource_integrity_verified` is **not** native binding verification. Generic
task folders do not identify the actual template-resource folder, and this
API does not invent a suffix or copy an unrelated project's Summary.rpp.

`app.circuit.register_python_result_template(parent_task, hb_task, post_task,
template_source, *, result_name, template_name, group, result_type, settings,
eval_type="single_run", create=False, conflict="error", expected_registration_sha256=None)` imports
one embedded Python registration into a dedicated Post task using the
versioned CST 2026.1 resource format. Only the explicitly tested native build
is supported; this is a resource-format adapter, not an undocumented VBA
AddTemplate command. Only the observed `single_run` format is accepted. Device
parameters, task/probe names, metrics and outputs belong to caller settings.
`inspect_python_result_registration(folder)` returns the descriptor and a
digest covering Summary.rpp, metadata and source; replacing a registration
requires conflict="replace" and that digest. Multiple registrations in the
same Post task are refused rather than truncated. Source is statically
checked and never imported, defined or evaluated by registration.

For the observed v11 single-module M0D layout, inspection also accepts the
native output-name list written after evaluation: a nonnegative count,
exactly that many unique names belonging to the registration, and the known
terminal flag. `native_output_count/native_output_names` report this index only;
they do not certify successful evaluation or result correctness. Unknown
expanded formats and multiple registration modules remain refused. The full
current Summary bytes participate in registration_sha256, so evaluation makes
an older digest stale. Inspect again and provide the new complete digest before
replacement. Replacement retains old resource bytes in its audit backup and
writes a fresh registration descriptor; it does not execute the template or
recompute HB, nor does it certify a subsequent native callback.
RPP `P/EP10` flags do not independently establish eval_type: the known-valid
reference using these flags declares single_run. Inspection returns eval_type
None with status not_independently_decoded and preserves raw flags. The
request declaration is reported separately as requested_eval_type; explicit
incompatible literals in source define() are refused without executing it.
No all_runs encoding or callback behavior is certified.

Registration configures/enables HB->Post, explicitly saves, closes and
reopens the owned project in the same DE. To establish archive persistence,
the task resource folder is moved to an audit backup outside the companion
directory after closing. Native reopening must reconstruct all three files
from the saved .cst; their contents, settings, registration descriptor and
task chain are compared. Backups and an audit receipt remain beside the
project in `.cst_automation_template_audits`. This is an explicit native
archive round-trip, not a file-existence test. On failure preserve partial
evidence; do not retry automatically or claim success. Returned
registration_persistence_verified certifies that round-trip only.

The DS iterator returns empty outside its active processing context, including
for the known-valid control. Thus native_template_enumeration_verified and
template_execution_verified remain False; registration does not certify
runtime calculation. It never calls Update, Start, EvaluateResultTemplates,
an EM/DC/HB solver, a mesh generator or a scan. Session build operation
`register_postprocessing_template` explicitly routes this facade on the
owning app and refreshes its project handle after reopening.


## Explicit session working paths and existing formal projects

`SessionManager.submit(..., operation='create_project'|'import_project', params=...)`
accepts optional absolute `working_path` (`.cst`) together with
`authorize_working_path=true`. Authorization covers only that exact path in
that durable request; no global directory allowlist is changed. Omitting both
retains the existing session-local `projects/<project_id>/model.cst` default.
Create/import reject existing destinations and paired results directories.
Import copies its explicit source and never saves over that source.

The explicitly registered `adopt_project` operation requires `project_id`,
`working_path`, `authorize_working_path=true`, `expected_digest` (SHA-256 of
the saved file), and a nonempty `review_note`. It opens that existing baseline
in place without copying or saving it during adoption. Later normal writes
operate on that authorized formal path. The durable owner, project ID, path,
digest and adoption review remain in the same session recovery records.
Destination claims, including queued jobs, are exclusive among sessions in
the same session root; different roots and external processes are not an
OS-wide ownership registry. Resume uses the original reference/project ID,
never a new adopt/import request. Offline tests do not certify native opening,
saving, recovery, or solving.
Failed project-operation journals retain their destination claim until
explicit reconciliation resolves the receipt, including failures before
the native-open result could be registered as a project. A state-only change
does not release an uncertain claim.

## Mandatory parameter → EM → HB workflow contracts

Standalone EM: an unbound session may submit `solve` for its registered project
without binding a workflow specification. Existing bound workflows retain their
checks; parameter changes and circuit/HB operations still follow their respective
contracts. For an authorized project not owned by another session, direct Python
callers may use `setup(path)` and `app.run()`. This does not bypass an existing
owning session or protected workflow contract.

`SessionManager.bind_workflow(session_id, credential, project_id, spec,
expected_revision=None)` binds an immutable, versioned engineering specification
to an idle registered project. CLI `bind-workflow --project-id ... --spec-file ...`
calls the same method. Updates require the
previous revision (compare-and-swap), invalidate previous evidence, and are refused
while any session job is queued/running or an old worker is alive. No CST is opened.

For native sessions, managed parameter → EM → HB requests require the bound
specification; omitting it is not a bypass. The separate unbound EM and guarded
`circuit-parameter-study-v1` routes retain their explicit admission conditions. Fake sessions remain
non-certifying fixtures; when bound they use the same contract validation. Once
bound, raw history and unmanaged parameter studies are refused. Typed model and
circuit configuration invalidates dependent evidence. The gate is enforced both
before durable queue acceptance/worker launch and again before project acquisition.
Queued jobs carry the contract revision; mismatches block rather than silently
adopting a newer contract. No existing running job is rewritten or interrupted.

Schema v1: `parameters` maps names to `value` (fixed) or `min/max` (independent
numeric range), plus `affects="em"|"hb"`; `initial_values` supplies all parameter
values. Values are finite and in native project units. `em_checks` and `hb_checks`
are nonempty native readback assertions: `source="parameter"` with `name`, or
`source="block_property"|"task_property"` with `name/property`; each carries
`expected` and optional nonnegative `atol`. Native getters are selected explicitly,
never arbitrary Python/VBA. Missing getters/values block rather than pass.
`hb_task` names the only permitted circuit solve task; `hb_request` specifies
the required `mode`. Other declared settings may be matched exactly.

`evidence_rules` is a nonempty mapping of numeric JSON field names to `min/max`
limits. Session operation `accept_workflow_evidence` accepts `project_id`,
`em_job_id` and an absolute `report_path`. It reads a saved analysis report with
`em_job_id`, `em_saved_digest`, `metrics`, and nonempty `artifacts` (absolute
`path/sha256`). The referenced EM job must be a successful native saved solve of
this project and current EM generation. The service computes comparisons and file
hashes, snapshots the report into its own receipt, and binds it to current
parameters and specification revision. HB cannot proceed without this receipt.
The caller cannot submit a passed flag. Reports are trusted analysis inputs,
not independent certification of the numerical algorithm that produced them;
native settings are separately re-read immediately before solver execution.

Parameter/geometry/EM configuration attempts invalidate EM and HB evidence before
the first native mutation; circuit-only changes invalidate HB settings observations
but retain matching EM evidence. Every solve rechecks relevant parameter values,
numeric independence and native assertions. Missing/changed artifacts, failed or
stale EM jobs, unknown parameters, fixed-value changes, out-of-range expressions,
wrong HB tasks/requests, and unsupported worker revisions fail closed.

The protected project also has a sidecar ownership marker. The legacy temporary
RunService EM/circuit routes reject marked projects before constructing an app;
they must use the owning session. This is an accidental-bypass guard, not a security
boundary against direct SDK access or deliberate editing of session files.
## Diagnostic observations for retained results and repeated messages

Dialog snapshots with the exact title `Results May Get Incompatible With Model`
use `error_code=cst_results_incompatible`. This identifies the prompt only: it
remains blocking, does not select a cache option, and does not clear monitor failure.

`validate_model` adds `message_consumption_verified=false`,
`native_run_message_binding_verified=false`, and `repeated_snapshot` (boolean when
both reads completed, otherwise null). Equality is an observation, not proof that
messages are historical. Raw observations and existing acceptance rules remain intact.

## HB carrier identity preflight

`cst_solver.circuit.native.resolve_hb_carriers(schematic, tree_paths, *,
read_parameters, expected_parameters, frequency_parameter, carrier_frequency, requested_id=None,
parameter_rtol=1e-10, parameter_atol=1e-12, frequency_rtol=1e-10,
frequency_atol=1e-8)` first resolves a single positive Schematic result ID
common to every specified spectrum, using the caller's verified stored-parameter
reader and the actual expected parameters (including frequency and direction).
It then reads each spectrum at the same explicit ID and requires exactly one
finite complex component at carrier_frequency. No max-ID, current alias,
other-run or per-path ID fallback. Frequency is in the same units as the
actual spectrum x axis and the named stored frequency parameter; caller must independently verify units and current
execution provenance. Both IDs and spectra are read through the supplied
schematic; no SDK connection, save or solve is performed by this helper.
Evidence is configuration/data observation only; solver_verified and
execution_identity_verified remain False. The stored-parameter reader is a
caller-supplied native integration and is not proven safe to invoke as a
reentrant VBA macro inside a running Post callback.
## Managed disabling of existing native HB tasks

Session `circuit`, `kind=build`, `settings.operation=disable_tasks` accepts exactly
`operation/tasks/review_note`. Each of 1..32 unique tasks supplies
its complete `task_name`, `expected_type` (`parameter sweep` or `spectral lines`),
and boolean `expected_enabled`. The session checks available Model3D state.
The legacy affirmative idle flag is optional and cannot override a running solver.
The worker capability is `disable-native-tasks-v2`; absent support rejects before
native access. Existing workflow ownership, stale-generation and digest checks
remain active; circuit mutation invalidates dependent HB evidence.

`app.circuit.disable_tasks(tasks, *, confirm_idle, review_note)` preflights every
existing task with DoesExist/GetTypeForTask/GetProperty(enabled) before any write.
It only sets enabled=False, reselects and reads back every target. Targets are
written deepest-first so a selected parent is never disabled ahead of its selected
descendants. Each step compares complete target observations with the preceding
verified state; only that step's target may change true to false. Unexplained changes
still fail, rather than attributing them to inheritance or concurrency. Receipts
include execution_order and observations. Initial request/before order is preserved.
It never creates,
deletes, Updates, evaluates templates or runs solvers. The facade does not save;
the session route saves using its existing handler and retains partial failure
audit. Reports distinguish before/after settings from solver/reopen/result retention
verification (not performed). No definition/result deletion is requested; preservation
of native stored results still needs engineering evidence.

Use existing `SessionManager.submit` / CLI submit, operation `circuit`. Standalone
RunService rejects this operation before app creation: it requires the owning
borrowed session. This is not a running-task abort or a global solver interlock.
Do not upgrade an active worker to obtain this capability; the owner controls any
separately authorized, idle-only handoff.

`setup.create_point_lumped_element(name, *, r, l=0, c=0, p1, p2, folder='')` 创建原生 `LumpedElement` 串联 RLC 点元件，端点使用显式坐标和 `SetP1/SetP2(False, ...)`；它不同于现有 `LumpedFaceElement` 接口。只生成受校验的建模命令，不求解。`read_lumped_elements` 接受完整原生 ByRef 元组；`read_lumped_elements_via_bridge` 在精确工程与空闲审阅下执行内部固定 ByRef 查询并校验一次性回执，不猜测。会话通过 `model_api` 与 `inspect(read_only_review=true, lumped_element_names=[...])` 暴露；桥接和真实工程读回尚待实测，`native_bridge_verified=False`。
# Named field monitor deletion

`setup.delete_field_monitor(name)` submits the recorded CST
`Monitor.Delete` command for exactly one named monitor. The session
`model_api` route validates the name before any calls in the batch.
It is a model-history change: session rebuild may invalidate existing results;
preserve needed results first. This submits a command and does not itself prove
that the monitor is absent after rebuild. It does not start a solver.

Linear SP task creation sets the frequency local unit and reads the effective
resistance unit from the task; it does not call SetLocalUnit for Resistance,
which CST 2026 rejects for this task type. Explicit Ohm readback is required
before impedances expressed in ohms are written.
### Focused port identity edits

`setup.delete_port(id_val, *, expected_type)` and `setup.rename_port(id_val, new_id, *, expected_type)` operate on one existing 3D port. IDs are positive integers; the target must match the expected native type, and renaming requires an unused destination. Each operation inventories before and after, submits one history entry, and fails with a receipt if the inventory differs. Identity readback does not verify port geometry, network connections, impedance or solver results. In session `model_api`, only one such operation is allowed per batch; the worker repeats identity verification after rebuild. These are offline-tested and based on recorded native commands, not new native acceptance.

### Existing schematic object position

New circuit specs may place Blocks and ExternalPorts with `native_position`, a
pair of finite native schematic coordinates strictly inside +/-50000. The
adapter translates these to CST's setter frame by adding 50000 to each axis and
returns requested coordinates, actual setter arguments, and native getter
readback. The legacy `position` property remains a direct CST setter-frame write
for compatibility; it must not be used for newly planned schematic layout.

`app.circuit.set_position(kind, name, position, *, coordinate_space="cst")`
changes one existing `Block` or `ExternalPort`. The default `cst` mode retains
the original setter-frame behavior and its finite coordinate range strictly
between 0 and 100000. Use `coordinate_space="native"` for signed native
schematic coordinates strictly inside +/-50000; it applies the same +50000
conversion as `native_position`. It checks existence, reads native position
before and after, and returns requested coordinates, setter arguments and actual
coordinates separately because CST can snap to grid. It does not save, solve,
create objects or certify engineering acceptance. A failed write/readback may
leave a partial change. The caller owns session fences, idle review, saving, and
any required visual review.

The service operation `circuit/build/set_position` accepts the same fields through
the owning session Python/CLI and saves the project; managed session fences still apply.

Owned sessions require an already running worker advertising
`circuit-position-v1` for the legacy move route. Native coordinate writes also
require `circuit-native-position-v1`; an older worker is rejected without
replacement before changing the project.

### Existing circuit task parallelization and result options

`app.circuit.configure_task_execution(task_name, expected_type, *, parallelization=None,
result_options=None)` changes only explicitly supplied settings on an existing
circuit simulation task of the expected native type. Parallelization accepts
`Maximum`, `None` (string), or a positive integer. Result option names and values
are case-sensitive native strings supplied by the caller from the actual task;
no enum defaults are guessed. Before and after getters are retained. A failed
write or readback may leave partial settings. This call does not save, validate,
run, or bypass any owning-session fence. Readback is not solver evidence.

Service `circuit/build/configure_task_execution` queues and saves the configuration
through the owning session Python/CLI. Owning
sessions require an already running worker advertising `circuit-task-execution-v1`;
older workers are rejected without replacement.

### EM-only guarded workflow (schema v2)

A workflow specification may use `schema_version: 2` and `mode: "em_only"` with exactly `parameters`, `initial_values`, `em_checks`, and `evidence_rules`. Rules, native EM checks, digest, ownership and invalidation have the same meaning as v1; parameter rules must affect EM. Circuit solve/study and HB-specific operations are rejected. This mode requires worker capability `parameter-em-only-v2` at binding and execution; existing workers must not be upgraded while active. Version 1 remains unchanged. Offline validation alone does not prove a native solve or convergence.

### Initial parameters and transient solver session routing

`model_api` now explicitly routes existing `para`, `new_material`, `T_solver`,
`set_gpu_acceleration`, `set_steady_state_limit`, `set_parallel_threads`,
`set_mesh_adaption`, and `set_mesh_auto` methods. Initial `para` calls permit
`log_flag=0`; the session still rebuilds and saves the complete batch.
After workflow binding, `para` is rejected: use bounded `set_parameters`.
Solver and mesh calls do not themselves start a solve.

`set_mesh_auto` maps PBA/Hexahedral to HexahedralFIT. For FIT it applies the requested lines per wavelength to `MeshSettings.Set "StepsPerWaveNear"` in the Hex group. The session checks `fit-mesh-density-v1` before dispatching this setting. The call does not independently set the far-field value. Native mesh output is needed to establish the effective density.

### Read a saved gyrotropic material

For offline inspection of a saved magnetic material,
`cst_automation.material_snapshot.read_gyrotropic_material(project_path, material_name)`
reads an exact named SI magnetic Gyrotropic material from the project's
`ModelCache/Model.mif`. It reports `larmor_rad_s`, `gyro_rad_s`, `damping`,
`bias_direction`, source path and file SHA-256 as `saved_model_cache` evidence.
Missing, ambiguous or incompatible material data raises an error. The cache
describes its saved snapshot and does not establish the current live material.

### Export from an open 3D project

Session operation `export_solid_stl` accepts only `project_id` on an idle,
registered MWS tab with worker capability `solid-stl-v1`. The normal artifact
receipt points to `manifest.json` (schema `cst-solids-v1`, project length unit,
global XYZ coordinates in mm, per-shape CST name, material, loose bounds,
relative STL file, bytes and SHA256). Use the cst-blender skill for a copied
project and verified Blender conversion. Each shape is tessellated by CST.

Session operations `export_complex_field_ascii` and `capture_model_view_png` take
`project_id` and use the existing native worker with capability
`model3d-export-v1`. Both are available through session submit (CLI or Python).
The field operation additionally takes a full `tree_path` below
`2D/3D Results` and optional positive numeric `step` in project length units.
It exports the currently stored complex Cartesian vector field at that leaf.
Capture selects the model view and exports a PNG. Each successful job returns
`path`, `sha256`, `bytes`, `project_id` and the registered `saved_digest`.
Files are created in the session's `exports/<job_id>/` directory. A repeated
request ID resolves to the original receipt. These operations change the native
display selection and write an artifact without rebuilding or saving the project.
The digest identifies the registered project file, not a specific result Run ID.

### Time-domain solver defaults

`T_solver()` and `configure_time_solver()` reset the hexahedral T solver with
Accuracy −30 dB and All S-Parameters enabled over the whole band. All Radiated
Powers is enabled when a Farfield monitor exists. Both use threshold 0.004
and one check. On an active HF Time Domain project, creating the first
Farfield monitor or deleting the last through the monitor API updates only
the power criterion. Explicit S-parameter ranges replace the default S check
and retain the conditional full-band power check. Set explicit accuracy
after initialization. Running an existing project does not apply defaults.

### Explicit single-port solver controls

Session model_api routes configure_td_controls(settings) and configure_fd_excitation(port=1,mode=1). TD settings support excitation_port/excitation_mode, pulse_widths, steady_state_db, normalization_ohm, and s_parameter_stop {threshold, checks, frequency_range}. They generate documented Solver.StimulationPort/Mode, NumberOfPulseWidths and AddStopCriterionWithTargetFrequency commands without Reset or Start. FD selects FDSolver.Stimulation only. Settings-only batches save without Rebuild. Native effects and convergence require current-run evidence.

`clear_em_results(confirm_delete=True)` routes the documented immediate model3d DeleteResults command, without adding replay history. Caller must preserve required results before explicit confirmation. This does not certify archive integrity or authorize a solve.

### Parameter-only geometry refresh

setup.update calls documented Application.RebuildOnParametricChange(False,False), processing affected blocks and preserving surviving parametric results. False raises before clearing the guard. This replaces SDK full_history_rebuild. Native IDs, parameter combinations and complex curves require project-specific verification.


## SAT/SAB geometry import in owned sessions

`model_api` routes `import_sat(filename, tpn="True", *, scale_to_unit=False)`.
Require an existing absolute `.sat` or `.sab` file; both use the same CST
`SAT.Read` route. `tpn` is a boolean or exact True/False string controlling
TypePECForNewMaterials, not units. `scale_to_unit` is strictly boolean; False
preserves legacy ScaleToUnit=0, True requests source-to-project unit scaling.
Review source and target units and verify imported materials and geometry
natively. The `sat_import` alias accepts the same keyword but is not separately
session-routed. This change starts no CST process or solver.


## Coordinate interface corrections
create_lumped_element uses documented LumpedElement with SetP1/SetP2 picked=False for explicit coordinates. Free wave-port ranges quote symbolic strings by default. Explicit False retains legacy text. Numeric range text stays unchanged.

### CST 2026 native 3D Optimizer

Use the registered project and its owning worker. Check `status` for
`native-3d-optimizer-v1` before submitting. If absent on a live worker, use the
[existing native worker handoff](guides/native_worker_handoff.md) with that
capability in `required_capabilities`. Use the original reference and project
ID. Perform the handoff when the existing task and DE are idle and saved.

`SessionManager.submit(session_id, credential, request_id, operation, params)`
and the session CLI use these payloads:

1. `configure_optimizer` saves the configuration. This replaces the Optimizer
   selection and goal list. Here is a payload to adapt to the project:

   ```json
   {
     "project_id": "model-main",
     "parameters": {
       "probe_l": {"min": 0.30, "max": 0.50, "initial": 0.40},
       "probe_w": {"min": 0.10, "max": 0.20, "initial": 0.15},
       "backshort": {"min": 0.40, "max": 0.65, "initial": 0.55},
       "feed_w": {"min": 0.07, "max": 0.13, "initial": 0.10},
       "offset_x": {"min": -0.04, "max": 0.04, "initial": 0.0},
       "taper_l": {"min": 0.15, "max": 0.35, "initial": 0.25}
     },
     "goals": [
       {"s_parameter": "S1,1", "operator": "<", "target_db": -15, "band": [135, 150], "weight": 2},
       {"s_parameter": "S2,1", "operator": ">", "target_db": -1, "band": [135, 150], "weight": 1}
     ],
     "max_evaluations": 30,
     "domain_accuracy": 0.01
   }
   ```

   Parameter values and frequency bands use the project units. Verify that the
   active solver covers the goal bands and produces the named 3D S leaves.
   TRF limits objective evaluations via `SetMaxEval`. CST treats this as an
   evaluation limit. Domain accuracy is over normalized parameter ranges.
   The weighted maximum-violation goals are summed. `1DC Primary Result`
   uses the exact `1D Results\\S-Parameters\\<leaf>` path and `magdb20`.
   The macro checks native parameter names, bounds and initial values. Goal
   setters are submitted with the macro. Review the goal table in CST before
   the first run, including ranges and weights.
2. After configuration succeeds, use a fresh request to submit `solve` with
   `{"project_id":"model-main","mode":"native_optimizer","config_job_id":"<job_id>"}`.
   The ID comes from the configuration job receipt. The worker requires the
   same project and saved digest and rechecks native vary settings before
   calling `Optimizer.Start` on Model3D outside history. This is distinct
   from a single EM solve or parameter sweep.
3. Poll `job` with the original solve job ID. It reports queue state and the
   active worker stage while CST is running. The result includes the bounded
   native `Result/Model.log` snapshots, before/after positive 3D Run IDs and
   their difference. Retention uses CST storage strategy `All`; a missing
   prior ID fails verification. Same-parameter evaluations may reuse an ID.
   Use `Result.read_s_parameter(leaf, run_id=...)` and the stored parameters
   to assess actual band coverage and violations. Job success reports returned
   execution and fresh saved result evidence. TRF convergence stays unverified.

On an already-owned Model3D handle the corresponding calls are
`app.configure_optimizer(parameters=..., goals=..., max_evaluations=...,
domain_accuracy=0.01)` and `app.start_optimizer(parameters=...)`.
The old incremental goal and parameter signatures issue migration errors
because they lack the result path, frequency band or explicit initial value.
Use the complete configuration call.
