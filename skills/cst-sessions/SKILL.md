---
name: cst-sessions
description: Bind CST work to its owning conversation, check session or job status, recover an interrupted operation, or hand off its worker.
---

# CST 所属会话与恢复

确定已授权的工程、已保存基线和本次操作范围。同一范围跨轮沿用；基线实质变化、未知写入或现场不明时，先核对原任务与工程。已有工程的单次 EM 可按[EM 仿真](../cst-simulation/SKILL.md)在已授权的宿主直接打开运行。其余在线工程操作默认使用所属会话。

首次 SDK 导入、许可证探测、原生 worker 启动或恢复（含 `resume`），以及后续原生调用，均在有许可证的宿主执行。Codex 命令指定 `sandbox_permissions="require_escalated"`，Windows 非交互 Python 使用[后台启动器](../keysight-ads-simulation/scripts/invoke_hidden.ps1)并保留日志、退出码和诊断弹窗。离线读取已有回执按[执行环境](../README.md#执行环境)操作。

## Windows 工程路径

**禁止把含中文等非 ASCII 字符的路径直接交给 CST SDK 打开可写工程、保存或另存。** CST 2026 曾在打开时返回正确的 `filename()`，保存时却在乱码目录另写一份，原归档仍为旧参数。仅供用户查看已有工程时，优先用 Windows Unicode 启动参数打开原文件，核实桌面窗口和目标目录下的模型。

- 直接调用 SDK 前用[路径检查脚本](scripts/cst_paths.py)的 `sdk_path(target, alias)` 校验。中文目录用空闲盘符临时 `subst` 映射工程父目录，保留 ASCII 文件名，把返回的别名原样传给 SDK。禁止对别名再做 `resolve()`。同一工程只开一次，映射保留到工程关闭，解除前复核归属。文件名含中文或无法映射时，先在获准的纯 ASCII 目录使用独立副本，关闭后按授权交付并核对依赖，保留原件。
- 打开后、修改前调用 `verify_project(env, project, target, alias)`，已有工程保存用 `save_checked` 复核文件身份、`filename()` 和 `list_open_projects()`。新建或另存前检查目标路径，写后立即核对两处读回。受管工程沿用所属会话，在原入口执行同等检查。
- 保存后从目标位置核对归档、参数与模型历史，交付前重开复核。遇到路径漂移、乱码、归档未更新或参数不符，立即停止后续写入和求解，保留现场。只清理已验证归属且有完整副本的本次产物。

## 选择运行环境

已安装插件与开发仓库分别更新。新任务先核对解释器、包来源和安装版本，再按实际 worker 的能力选择接口。已有会话沿用原恢复引用、解释器和 worker；不要因另一个环境更新而切换正在运行的任务。许可证、解释器路径、远程地址和本机运行选项由各宿主单独配置。只分析已保存的结果时不必新建会话。

## 日常操作

同拓扑多工况共用一个 project_id，按[参数研究](../cst-parameter-study/SKILL.md)默认配置并运行原生扫参，先查已有工况和任务。

CST 空闲由所属会话自动核对。不要询问用户是否空闲，也不要自行填写 `confirm_idle`。
若有在途任务，继续跟踪原回执。状态未知时检查原 worker、弹窗和求解记录。
`session-idle-v1` 支持在恢复前读取当前打开工程的 EM 状态。DS 全序列状态另按任务凭据判断。
运行、丢弃修改、接受新基线等授权独立于空闲检查。

新 MWS 用[后台建模任务](../../docs/guides/task_cli.md)绑定原 Python 和生成函数，提交单份计划，按已有授权对可丢弃草稿启用 `--recover-draft`。保存原引用、task ID 和计划摘要。用 `--follow` 保持跟踪，读取 JSON 状态。观察终端关闭后先查 `status`，运行中用 `watch`，调度进程意外退出时用 `resume --follow`。暂停用 `stop`。

遇到 `needs_repair`，Codex 主动按[报错后修改源码](../../docs/guides/task_cli.md#报错后修改源码)循环处理。取最新失败 job、诊断、调用、源码版本、候选行和关闭回执，改生成器并检查新计划，再用 `resume --repair-plan … --repair-for … --repair-note … --follow` 接续。若 `progress.stalled` 为真，查过往错误及修订，重新分析并换方法。中断后从原任务取回同一上下文。遇到 `needs_review` 核查原 job 与现场。正式工程和保留项核实后再 `clean`，该操作会清理授权丢弃的成功过程草稿。

- **首次绑定。** 在本仓库固定的 `work/sessions` 根目录登记会话，以 `work/conversations` 中的新 UUID 引用绑定并告知用户恢复引用路径。新对话或分叉默认新绑定，明确接续时沿用旧引用。命令见[首次绑定](references/session-operations.md#首次绑定)。
- **日常提交或读状态。** 复用对话的引用、worker、DE 和明确的 `project_id`，使用稳定的 `request_id`，分阶段写入时同时使用稳定的 `stage_id`。只查状态时，在所属引用上用 `status` 和必要的 `job --job-id JOB_ID` 读取并报告。仅有请求 ID 时按[状态查询与提交](references/session-operations.md#状态查询与提交)定位原任务。通过同一虚拟环境的 CLI 或 `SessionManager` 访问原 worker。禁止无 PID 附加、按当前活动窗口选工程或用独立脚本接管已绑定工程。
- **创建、导入或续用工程。** 新 MWS 用[建模计划](../../docs/guides/model_flow.md)，几何写入前按真实参数预览并等候审阅。续改、同拓扑扫描与未知状态恢复复用原工程。先原位修正，历史写坏的可丢弃草稿按[无人值守恢复](../../docs/guides/build_recovery.md)核实关闭，再在同一 DE 重建。按操作读[新工程与初始参数](references/project-lifecycle.md#新器件从空工程开始)、[正式路径](references/project-lifecycle.md#操作前确定一个目标)或[原位角点核验](references/project-lifecycle.md#一次配置原位核验)。参数刷新、既有基线和停止范围见[已有操作](../../docs/guides/reusable_operations.md)。
- **跨轮建模、EM→电路或优化。** 进入依赖阶段前按[工程阶段清单](references/workflow-checkpoint.md)核对当前要求、输入和证据。用户纠正要求时先更新清单。受管参数→EM→HB 链在空闲时绑定获准规格，并执行[工作流检查](../../docs/guides/workflow_enforcement.md)。

## 异常、交接与关闭

单独的 SAT/SAB 导入阶段应保留前一阶段完整实体读回，并列明新增实体的体积和材料。若使用 CAD 临时材料，在下一阶段逐一赋值并核对。支持 `sat-transient-review-v1` 的 worker 可在保存后[自动复核一次短暂空白窗口](../../docs/guides/session_completion_monitor_evidence.md)。遇到 `verified_sat_after_transient_window`，跟踪原任务的下一份独立读回，避免重复导入。

- 超时、断线、未知任务或 worker 失联时，先查原 job、进程、弹窗及工程，按[接续原任务](references/session-operations.md#接续原任务)恢复原队列。有恢复或维护需求时才读[相应异常与交接分支](references/session-operations.md#按现场选择处理程序)。
- 交付时按[工程交付与过程工程清理](../cst-project-lifecycle/SKILL.md)主动收尾本任务的过程工程。单个标签用 `close_project`，结束时加 `release_if_empty=true`，核实空 DE 已退出。用户要求结束整个 DE 时用 `close` 并核实进程退出。使用稳定的 request-id。
- 核对实际加载的解释器、模块和 worker 能力时查[环境与能力](references/runtime.md)。版本更新后以当前 worker 的能力读回为准。私有凭据和工程资料留在当前工程环境。
