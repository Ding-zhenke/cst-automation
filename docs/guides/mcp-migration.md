# 从旧 MCP 工具迁移到 Python / 所属会话 CLI

`cst_mcp`、协议 SDK extra、服务器和工具注册入口已移除。分析与报告在
`cst_automation`，执行仍由 `cst_solver`、`tpc_service` 和原所属 worker 完成。
本表按删除前 `tools.py`、`session_tools.py`、`circuit_tools.py` 的全部显式注册操作整理；
它是调用迁移表，不新增业务后端，也不授权重跑历史任务或修改全局客户端配置。

先按 [SKILL 与 API 发现](api-discovery.md)获取当前签名。下文 `service` 为已有
`RunService`，`manager` 为原 root 的 `SessionManager`，`sid/credential/project_id/request_id`
均取自原私有引用和回执，不复制示例身份。临时服务与持久会话不是可互换的工程所有者。

## 通用工具（10 项）

| 旧工具名 | 现有调用 | 保留的边界 |
|---|---|---|
| get_capabilities | `diagnose_environment(probe=False)` + `describe_api(query)`；现有实例 `service.describe()` / `manager.status(sid, credential)` | 接口与安装环境离线查询；没有注册工具表。worker 能力以原实例状态为准。 |
| get_api_help | `cst_automation.discovery.describe_api(query, limit=10)`；CLI `python -m cst_automation api QUERY --limit 10` | 不实例化 setup、不启动 CST。 |
| open_project | `service.open_project(project_path, copy=...)` | 仅登记旧临时服务工程。所属会话用 `manager.submit(..., "import_project", params)` 或经审阅的 `adopt_project`；不能自动导入已有绑定工程。 |
| get_project_state | `service.projects()`、`service.list_jobs()`、`service.describe()` | 按 project_id 过滤既有记录；所属工程读原会话 status。 |
| run_simulation | `service.submit("solve", project_id=..., project_path=..., request_id=..., params={"run_id":..., "note":...})` | 所属工程用 `manager.submit(..., "solve", params)`；后台持久任务不依赖临时服务宿主。 |
| get_job_status | `service.get(job_id)` | 所属任务用 `manager.job(sid, credential, job_id)`；保留原诊断与状态。 |
| get_results | `service.result(job_id, require_success=True)` | 默认拒绝未成功任务；仅显式诊断用 `require_success=False` 读部分摘要，不能将其称为成功结果。 |
| close_project | `service.close_project(project_id, save=True)` | 只关闭服务拥有的会话；所属工程用原会话 close_project 操作，关闭整个 DE 另需原授权。 |
| analyze_s_parameters | `read_series_csv(csv_path)` → `analyze_series(freqs, column, metric=..., threshold_db=..., criterion=..., max_gap_ghz=..., resonance_kind=..., data_source=...)` | 两函数均在 `cst_automation.analysis`；选择真实列，频率 GHz、判据 dB。批量交付优先下方 recipe。 |
| export_report | `cst_automation.reporting.export_report(analysis=..., workdir=..., out_dir=..., series=..., title=..., formats=..., meta=...)` | 现有渲染器与目录限制保留；端到端用 `recipes.analyze_s_parameter_file(csv_path, output_dir=..., metric=..., threshold_db=...)`。 |

报告 recipe / CLI 只返回有界摘要、源文件 hash 和产物路径，JSON/CSV/HTML 保存完整数据：

```powershell
python -m cst_automation analyze INPUT.csv --output-dir OUTPUT --metric "S1,1" --threshold-db -10
```

程序导入迁移：`cst_mcp.analysis` → `cst_automation.analysis`；
`cst_mcp.reporting` → `cst_automation.reporting`；`ToolError` →
`cst_automation.errors.AutomationError`。错误保留 `code/message/details/retryable`，
不再套协议 ContentBlock。领域扩展使用 `RunService.register_handler/register_workflow`
或直接组合公共 Python API；旧 `register_tool` 没有新的协议注册替身。

## 会话工具（20 项）

以下 Python 方法都属于 `SessionManager`。CLI 的公共前缀为：

```powershell
python -m tpc_service.sessions --root ABS_ROOT --reference ABS_REFERENCE COMMAND
```

`ensure` 在引用文件里持久保存 binding/request ID；已有引用沿用原值。
`review` 是实际审阅得到的 JSON 对象，保留原校验字段和授权，不能用占位确认替代。

| 旧工具名 | Python 方法 | CLI COMMAND |
|---|---|---|
| `accept_cst_completed_static_recovery` | `accept_completed_static_recovery(sid, credential, **review)` | `accept-completed-static-recovery --review-file ABS.json` |
| `begin_cst_failed_static_worker_handoff` | `begin_failed_static_worker_handoff(sid, credential, **review)` | `begin-failed-static-worker-handoff --review-file ABS.json` |
| `begin_cst_dead_static_worker_recovery` | `begin_dead_static_worker_recovery(sid, credential, **review)` | `begin-dead-static-worker-recovery --review-file ABS.json` |
| `review_cst_model3d_archive_postopen` | `review_model3d_archive_postopen(sid, credential, **review)` | `review-model3d-archive-postopen --review-file ABS.json` |
| `review_cst_model3d_archive_drift` | `review_model3d_archive_drift(sid, credential, **review)` | `review-model3d-archive-drift --review-file ABS.json` |
| `begin_cst_model3d_archive_recovery` | `begin_model3d_archive_recovery(sid, credential, **review)` | `begin-model3d-archive-recovery --review-file ABS.json` |
| `finish_cst_model3d_archive_recovery` | `finish_model3d_archive_recovery(sid, credential)` | `finish-model3d-archive-recovery` |
| `recover_cst_native_worker_handoff` | `recover_native_worker_handoff(sid, credential, **review)` | `recover-native-worker-handoff --review-file ABS.json` |
| `begin_cst_native_worker_handoff` | `begin_native_worker_handoff(sid, credential, **review)` | `begin-native-worker-handoff --review-file ABS.json` |
| `finish_cst_native_worker_handoff` | `finish_native_worker_handoff(sid, credential)` | `finish-native-worker-handoff` |
| `bind_cst_workflow` | `bind_workflow(sid, credential, project_id, spec, expected_revision=...)` | `bind-workflow --project-id ID --spec-file ABS.json [--expected-revision REV]` |
| `ensure_cst_session` | `ensure(binding, request_id)` | `ensure` |
| `get_cst_session` | `status(sid, credential)` | `status` |
| `submit_cst_session_operation` | `submit(sid, credential, request_id, operation, params, operation_id=...)` | `submit --request-id ID --operation OP --params-file ABS.json [--operation-id ID]` |
| `get_cst_session_job` | `job(sid, credential, job_id)` | `job --job-id ID` |
| `resume_cst_session` | `resume(sid, credential)` | `resume` |
| `close_cst_session` | `close(sid, credential, request_id)` | `close --request-id ID` |
| `begin_cst_worker_upgrade` | `begin_worker_upgrade(sid, credential, confirm_idle=True, required_capabilities=...)` | `begin-worker-upgrade --confirm-idle [--require-capability CAP]` |
| `finish_cst_worker_upgrade` | `finish_worker_upgrade(sid, credential)` | `finish-worker-upgrade` |
| `reconcile_cst_session` | `reconcile(sid, credential, **review)` | `reconcile --review-file ABS.json` |

`submit` 的所有既有 operation 名与 params 结构保持原服务契约，包括模型、求解、
结果导出及受审阅恢复；查 [PUBLIC_API](../PUBLIC_API.md) 和安装库签名，不重新拼写白名单。
会话凭据、保存摘要、project/request/stage ID、工作流版本、能力与执行侧校验仍生效。
CLI 与 Python 调同一 manager，恢复方法也不换 worker 所有权。

查询遗失回执用 `manager.request_status(sid, credential, request_id)` 或
`request --request-id ORIGINAL`，不会启动 worker。`not_found` 不等于安全重提。
提交错误保留 `details.stage/submission_state/request_id/job_id/next_step`；未决提交按
原 request ID 查 job/现场，不能换 ID 重放。恢复过程见[会话指南](conversation_sessions.md)。

## 电路工具（17 项）

离线预览直接调用 `cst_automation.circuit_preview.preview_circuit(spec, destination)`，
工作目录要求由调用方明确保留；服务用途可用 `tpc_service.circuit.contained(workdir, path)` 校验。
其余行复用 `tpc_service.circuit.register_circuit_handlers` 的原业务 handler。
独立且未绑定工程的通用服务调用模板为：

```python
job = service.submit(kind, project_id=project_id, request_id=request_id,
                     params={"workflow": "circuit", "operation": operation, **inputs})
```

已属于持久会话的工程使用原 manager / CLI，不能临时创建服务接管：

```python
job = manager.submit(sid, credential, request_id, "circuit", {
    "project_id": project_id, "kind": kind,
    "settings": {"operation": operation, **inputs},
})
```

CLI 将同一对象写入 UTF-8 JSON，用 `submit --operation circuit --request-id ID --params-file ABS.json`。
表中的 inputs 是旧工具除 project_id/project_path/request_id 外的原字段；不改单位或结果语义。

| 旧工具名 | kind | operation / 直接函数 |
|---|---|---|
| `preview_circuit` | `offline` | `preview_circuit` |
| `inspect_circuit` | `build` | `inspect` |
| `set_circuit_position` | `build` | `set_position` |
| `configure_circuit_task_execution` | `build` | `configure_task_execution` |
| `configure_circuit` | `build` | `configure` |
| `configure_circuit_transient_task` | `build` | `configure_transient_task` |
| `configure_circuit_steady_state_task` | `build` | `configure_steady_state_task` |
| `configure_circuit_task_ports` | `build` | `configure_task_ports` |
| `configure_circuit_nonlinear_model` | `build` | `configure_nonlinear_model` |
| `add_builtin_result_template` | `build` | `add_builtin_result_template` |
| `stage_circuit_postprocessing_template` | `build` | `stage_postprocessing_template` |
| `register_circuit_postprocessing_template` | `build` | `register_postprocessing_template` |
| `configure_em_time_settings` | `build` | `configure_em_time_settings` |
| `run_circuit_parameter_study` | `study` | `run_parameter_study` |
| `run_circuit_task` | `solve` | `run_task` |
| `read_circuit_results` | `build` | `read_results` |
| `package_circuit_project` | `build` | `package` |

原字段范围：配置保留 `spec`、task/settings/create、端口、模型、位置与坐标系；
模板保留 parent/hb/post task、source、registration hash 和冲突策略；求解保留
`task_name/mode/expected_results/reuse/note`；读取保留 `tree_path/run_id/destination`；
研究保留完整 `spec`；打包保留 destination。精确签名、枚举和必填项以安装库及
[电路指南](circuit_cosimulation.md)为准。配置不隐式求解，失败保留原回执和已有产物。

`study/run_parameter_study` 仍要求 `circuit-parameter-study-v1` 和未绑定其他受保护工作流、
无遗留 ownership marker、保存基线、空闲已解析会话；两侧核验规格/工程摘要。
绑定 EM-only 或参数→EM→HB 的工程不能绕过原契约。旧 worker 不支持时报告缺项并走受控升级。

## 加载矩阵、几何扫描与场的证据

每个改变 EM 输入的几何点须有自身的参数读回、EM 结果身份、self 块更新、DS 加载态 SP 和完整复数矩阵。
当前逐点后端有 em 就每点重算，不能假称自动复用两态 EM。结果属于指定 task/run/case，
端口顺序、模式、参考面、单位和参考阻抗必须有来源。裸 EM 矩阵不能替代加载 DS 矩阵。

`CircuitResult.export_touchstone_sweep` 读取原生正 Run 并按 expected_parameters 验证；
`StudyResult.export_touchstone_sweep` 读取不可变 case 归档。两者不追随当前 run 0 冒充历史，
完整 N×N 与共同频轴均核对。场重构另需对应几何的复场基与加载态激励，S 矩阵没有空间场。
见[场路流程](../../skills/cst-metasurface-cosimulation/references/workflow.md)及
[场重构边界](../../skills/cst-metasurface-cosimulation/references/fields-and-pitfalls.md)。

历史报告中的 MCP/stdio 测试只陈述当时证据，不能外推本轮原生执行。
本次迁移不会自动重启已运行 worker；安装库、技能、worker 分别核对。
文档长度、工具定义数量和文件产物可静态比较；没有真实模型调用记录时，不报告实测 token 节省。
