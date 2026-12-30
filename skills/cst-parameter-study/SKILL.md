---
name: cst-parameter-study
description: 同拓扑只改参数、多个尺寸分别仿真、其他条件保持一致或多工况对比时，默认在一个 CST 工程做原生参数扫描。Configure or run CST Parameter Sweep, prepare server scans or native 3D Trust Region optimization.
---

遵守[完整阅读规则](../README.md#完整阅读规则)。

# CST 参数研究

## 同拓扑多工况默认走 CST 原生扫参

按频段切换 F 求解器时，先读[分段与采样表联动](../cst-f-solver-settings/SKILL.md#用-fmin-和-fmax-切换)。每段一个独立序列，`fmin`、`fmax` 各取一个值，核对有效频带和总工况数。

用户说“分别跑几个长度”“其他条件保持一致”“对比几组参数”时，即使未写“扫参”，
也先检查拓扑、端口身份、求解任务和固定条件。只改变数值或联动公式时，复用一个
`project_id`、同一 worker 和 DE，先设计参数轴再写建模代码。新器件只建一个参数化工程。
已有模型缺少联动时先原位补公式，禁止按参数值循环建工程、另存副本或开多个 DE。

例如两侧各用 50、100、150 µm 等长引线去嵌。定义一个独立轴 `FeedLen`，
两侧引线、板边和波端口位置随它变化，板长为 `固定段长度 + 2*FeedLen`，按实际方向
核对两端参考面偏移与焊盘位置。本例两端偏移均为 `-FeedLen`。三组工况共用一个序列，
两端独立扫描会误生成九组。已验收的同基线点可复用，只扫缺点并标明原结果来源。
基线或参数绑定已变化时先核实可比性。具体请求见[单工程启动示例](references/axes-and-acceptance.md#单工程启动示例)。

若用户明确要求分工程，或拓扑、端口连接或求解任务确需独立模型，先说明拆分依据。
逐点依赖、工作流保护或 worker 能力缺口优先在原工程按允许的流程处理，记录原因。
原生任务已提交后先查原 job、日志和结果，状态未明时停止追加求解。


续跑前按[逐点记录](references/reconcile.md)比对当前输入与已有工况，先查在途或状态不明的任务。原生整批扫描按原 job 与正 Run ID 核验。逐点核对只补充[会话阶段清单](../cst-sessions/references/workflow-checkpoint.md)，不能替代工作流检查。

确认工程、参数/公式与单位、独立轴、基线、预期工况及输出。实际操作使用[所属会话](../cst-sessions/SKILL.md)。原生扫描能表达所需轴、任务依赖和输出时优先使用。配置前必读[采样、参数绑定与结果验收](references/axes-and-acceptance.md)，清点范围、端点、零值、组合数、极值约束、替换范围及结果存储。

| 任务 | 支持的路径 |
|---|---|
| 配置或运行原生 3D Optimizer | 按[原生 3D Optimizer 接口](../../docs/PUBLIC_API.md#cst-2026-native-3d-optimizer)核对所属 worker 的 `native-3d-optimizer-v1`、变量边界、初值、频带和权重。用 `configure_optimizer` 保存配置。独立获准启动后，用同项目和配置 job ID 提交 `solve(mode="native_optimizer")`。按原 job、原生日志和正 Run ID 核实结果。 |
| 准备服务器扫描 | 在指定工程用专用会话 `configure_sweep` 配置，核对角点、恢复基线并保存工程、必要配套数据和配置 Python。按[工程生命周期](../cst-project-lifecycle/SKILL.md)交付。服务器准备授权仅含配置和交付。 |
| 配置原生 EM 序列 | 底层 `app.configure_sweep` 写原生配置；专用会话操作另执行常规模型重建、消息检查和保存。变更前保存所需结果。正常返回的重建可通过 INFO-only 队列；WARNING、ERROR、未知消息或重建未正常完成，按原回执审阅。绑定工程使用专用操作，按[绑定检查](../../docs/guides/workflow_enforcement.md)处理失效；受保护工程禁止通过 raw history 或 `model_api` 扫参配置方法旁路。 |
| 执行原生 EM 扫描 | 核对启动授权、全部启用序列和 worker 能力。独立 MWS 在原会话提交一次 `solve`，带 `sweep_config_job_id`，默认选择 `native_parameter_sweep`。旧版已审阅配置和受保护工作流按[启动示例](references/axes-and-acceptance.md#单工程启动示例)分流。按原 job、原生日志及实际 Run ID 逐点验收。 |
| 每点依赖上个结果、原生任务无法表达要求，或用户明确指定逐点控制 | 已绑定会话按[参数修改示例](../../docs/guides/reusable_operations.md#参数修改示例)执行 `set_parameters`，审阅回执后提交已授权的 `solve`。当前发布的 `app.update()` 用 `RebuildOnParametricChange(False, False)` 刷新，假返回值报错；`run_checked` 不附加一次重建。核查实际 worker 版本。一次工程观察保留过两组参数和四条 S 叶，其他工程及保存重开仍须核验。 |
| 原生电路或场路研究 | 先核对 Design Studio 原生扫描及任务链。确有逐点证据、依赖或控制需求时，尚未绑定受保护工作流的工程可按[电路研究入口](../cst-circuit/references/parameter-studies.md)使用所属会话 `circuit(kind=study)`，要求 `circuit-parameter-study-v1`；它会保存和求解。已有受保护工作流或遗留 ownership marker 的工程拒绝此入口，不能改用底层 `app.circuit.run_parameter_study` 绕过。 |
| 已完成扫描的逐点 Touchstone 或已有结果分析 | 按[结果技能](../cst-results/SKILL.md)在许可宿主用 `Result.export_touchstone_sweep()` 读取保存的工程，无需启动 DE 或求解。按实际正 Run ID、存储参数组合和完整复数矩阵导出，对照预期组合逐一核验。配置不保证每个预期工况已有结果；同一参数状态重算可覆盖 ID。单纯导出无需额外 HB 证据。 |
