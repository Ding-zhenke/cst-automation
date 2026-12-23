---
name: cst-modeling
description: Plan, preview or edit CST solids, curves, materials (including magnetic permeability tensors and gyrotropic ferrites), boundaries and ports. Use also for read-only inspection of discrete-port coordinates, impedance and length.
---

遵守[完整阅读规则](../README.md#完整阅读规则)。

# CST 建模

同拓扑只改参数跑多组时，先读[参数研究](../cst-parameter-study/SKILL.md)，默认一个参数化工程做 CST 原生扫参。建模计划按拓扑建立，避免按取值循环建工程。

查看既有端口时，直接从[只读检查离散端口](#只读检查离散端口)开始。实际工程操作使用[所属会话](../cst-sessions/SKILL.md)。先维护可复现的建模 Python，同拓扑改参和明确可修的局部问题优先原位修正。新器件或确需重建时从空工程开始。

**Codex 新建 MWS 必读[建模计划](../../docs/guides/model_flow.md)**。默认用 `prepare_build` 绑定预览、阶段与验收值，通过[后台任务](../../docs/guides/task_cli.md) `build` 或 `start_build` 按依赖推进。已有工程或计划尚未覆盖的操作，使用对应专用 API，仍执行参数引用检查及分阶段读回。用户直接试值时保留数值。

用户明确要求续改、恢复或读取指定工程，或存在无法从源码重建的内容时，使用原工程。明确保留原工程的同拓扑参数、材料、网格与扫描更新复用原 project_id、worker 和 DE。求解、读取和扫描准备按各自授权执行，保持输入身份；调用失败先查原任务。

## 操作与审阅

**默认参数化建模。** 新建和重建时先在 CST 参数表定义独立设计量与模型频带上下限
`fmin`、`fmax`（含下限为零的工况），原工程沿用已有等效参数名。频带调用
`set_frequency_range("fmin", "fmax")`。实体范围、轮廓顶点、层厚、孔位、阵列间距、
装配位移和端口坐标用参数名或联动公式。预览用数值，提交保留公式。
生成预览摘要前执行[参数引用检查](references/geometry-review.md#提交前检查参数引用)，
修正意外固定的设计量。用户指定固定、坐标基准和导入外形等例外按实际含义处理。

提交建模写入前读 [API 操作与参数语义](references/api-selection.md)，并检查当前运行库的
模块路径、真实签名和会话白名单。列出本次对象、采用的 API、输入参数与依赖阶段。
API 生成 VBA 是正常实现；调用方重新拼接已有 Brick/Cylinder/Transform 等命令是绕过
API。不得用自拼原生命令代替已有 API 来完成整台设备。若已有可复现建模 Python，整机
修改同步更新该源代码。会话未路由已有方法时补显式路由；确实
没有封装的可复用操作才补 API。最小原生命令只用于有依据的真实缺口，需说明缺少什么。

设计或修改领域器件的晶格、相位、拓扑或器件结构时，同时加载可用的领域 skill。TPC 加载 `topological-modeling`
及相关晶格/模板技能，让领域包决定晶格、相位和路径；本包负责通用 CST 操作，不
引入领域包依赖。不能因为底层都调用 CST 就跳过领域建模规范。

- 建模、改参或提交几何前，必读[参数预览与分阶段构建](references/geometry-review.md)。以同一组真实参数作等比例预览，等待审阅；保留表达式、依赖、单位、工况、几何检查及阶段验收证据。
- 创建实体或曲线成体、改变材料赋值前，必读[材料前置检查](references/port-material-review.md#材料前置检查)：列出所有将引用的材料名，在当前工程先创建或导入缺失材料并检查该阶段回执与 CST 消息，再提交依赖几何。几何 API 的 `material=` 只引用名称，不会自动定义材料；空工程不能继承其他工程的材料。
- PCB、封装分层建模时，先按[同层实体合并](references/geometry-review.md#同层实体合并)分组。同层同材质、物理连续且无需独立引用的分块默认用 `boolean_add`（CST Solid.Add）合并。导体还要确认同一网络。仅画[爆炸图](../cst-figures/references/exploded-view.md)时保持原工程不变。
- 设置磁导率或旋磁材料时，先按[磁导率与旋磁材料](references/model-operations.md#磁导率与旋磁材料)选择模型及单位，再核对材料定义和实体赋值。
- 设置材料或边界时，读[物理表示与边界](references/port-material-review.md#物理表示与端口审阅)及[材料与单位](references/model-operations.md#材料与单位)或[边界与背景](references/model-operations.md#边界与背景)。改变参考或端接阻抗时先区分[阻抗的含义](references/port-material-review.md#阻抗与匹配)。

## 创建或替换端口

先按[真实参数预览](references/geometry-review.md#参数与几何审阅)标出端口编号、截面或两条接触边、方向、模式和参考面，等待审阅。在所属工程按[端口创建与替换](references/model-operations.md#端口创建与替换)选对应 API 和 worker 能力；板端馈电或有限宽度焊盘追加[微带接触边](references/model-operations.md#微带接触边)。替换前归档所需结果并记录目标及保留端口，完成后核对实际类型、属性、端点或模式数，以及保留端口。建模交付止于本次写入、保存与可取得的原生读回。

## 只读检查离散端口

按[离散端口原生只读](references/model-operations.md#离散端口原生只读)向原工程所属会话提交 `inspect`，传入请求的 `discrete_port_ids`。交付工程身份、端口编号、请求的实际坐标、阻抗或几何长度、单位和查询错误。已有明确匹配工况的读回回执也可直接查阅。只读流程在取得请求项或定位缺失字段时结束，无需预览、重建、生成缓存或求解。

## 设置与验收

选择或改变网格、频带、自适应策略时读取 [cst-mesh-frequency](../cst-mesh-frequency/SKILL.md)，
只选当前求解器对应章节。配置扫描时使用 [cst-parameter-study](../cst-parameter-study/SKILL.md)；
实际求解时使用 [cst-simulation](../cst-simulation/SKILL.md)。仅建模或沿用已审阅设置时不预加载这些流程。

每个依赖阶段保留稳定 stage_id/request_id，重建、读实际消息，再用 inspect 核对参数、
实体、材料、体积和关键点；端口/设置使用相应真实读回能力。缺读回就保留未验证，不
用 history 调用成功代替。是否补界面检查取决于该字段是否影响当前判断或属于明确交付项；
不为消除所有 unverified 标记逐项截图。关键材料、激励或设置存在矛盾时须查清后再依赖它。
超时查原任务与现场，不复制/重放未知阶段。探测输出在 Python
写报告，不污染模型回放历史；弹窗按实际标题、正文、按钮和进程归属诊断。

**Codex 主动纠错。** 用 `build --source 绝对路径 --generator 函数名 --follow` 提交单份计划。对已授权的可丢弃草稿加 `--recover-draft`。持续跟踪至验收或具体阻塞。遇到 `needs_repair`，按[报错后修改源码](../../docs/guides/task_cli.md#报错后修改源码)当轮处理，沿用原设计授权。核对 `repair_context`、原 job 异常、`model_api.calls[序号].方法`、CST 消息与实际源码。定位原因后编辑原 Python，重新生成计划并核对设计与验收项，记录原因和改动，接续后继续观察。重复报错时查上游对象、命名、单位和依赖，改变修正方法。保持原验收强度。仅改 JSON 会丢失可复现性。
遇到 History Error，按[定向 API 流程](../../docs/guides/cst_dialogs.md#历史错误优先代码诊断)
核对所属窗口并确认单一 OK，跟踪原调用返回。直接使用现有建模授权，无需申请桌面控制。
提交前报错就地改代码，已保存且可安全修正的工程用原位更新。对已授权丢弃且历史写坏的新草稿，用[无人值守恢复](../../docs/guides/build_recovery.md)核实[关闭回执](../cst-sessions/references/project-lifecycle.md#放弃失败草稿)，改代码后复用同一 DE 重建。避免新增会话、重复提交或跳过失败步骤。

**交付视图。** 材料按名称分色，沿用指定颜色，核对[材料颜色表](references/port-material-review.md#材料前置检查)。
保持 Axes 和 Bounding Box 开启。支持 `model-build-v1` 的 worker 在几何阶段保存前
打开包围盒并执行 Reset View，首次还检查坐标轴。交付时在最后一次重开后或最后阶段完成后
向所属会话提交 `reset_view`（仅传 `project_id`）。检查 `view_reset.returned=true`
和 `view_reset.visibility` 中 `axes`、`box` 均为 `On`。控件不可读时用目标窗口只读截图
核对，并说明缺项。直接使用已授权的 Python 建模脚本时，保存前依次调用
`app.cst_file.model3d.Plot.DrawBox(True)` 与 `app.reset_view()`。

交付原工程最终 CST、必需配套目录、可复现建模 Python 和所需 PNG；阶段副本、备份、
额外矢量格式和压缩包按用户需求提供。继续工作时复用原 DE。结束时清理本任务的过程工程，核实空 DE 已退出。
分别报告配置提交、原生读回、几何重建、实际求解和数值收敛；不以其中一项代替另一项。

## 建模结束后的过程文件清理

建模任务结束、正式 CST 及配套数据和依赖核验通过后，按[工程交付与过程工程清理](../cst-project-lifecycle/SKILL.md)主动收尾。通过所属会话保存、关闭、退休本任务已完成用途的过程工程，核对回执和路径后删除，包括登记为 `working` 的过程副本。仍在使用、状态不明或用户指定保留的工程继续保留。
