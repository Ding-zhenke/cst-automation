# CST 与 ADS 任务分派

已有工程先原位修正，失败草稿沿用原会话，确认旧标签关闭再重建。CST 同工程或转 ADS 前做[场路交接检查](../../../docs/guides/cosimulation_handoff.md)。直接 Python 调用和手动试值保留数值输入。

按阶段追加技能，链接为条件入口。普通工程任务按实际目标验收，发现可复用缺陷或需登记实机证据时加载现场验证。调用运行库时核对模块位置，使用原生 worker 时检查该 worker 的能力。已有导出文件、日志或匹配回执可直接读取。

## 执行环境

本机首次原生 CST 或 ADS 调用使用能访问许可证的沙箱外宿主。Codex shell 命令从第一次起指定 `sandbox_permissions="require_escalated"`，包括 CST SDK 导入、`doctor --probe`、原生 worker 启动或恢复、连接与打开工程、原生读结果、求解，以及 ADS 原生操作。已有经授权的宿主服务可复用所属 worker。工程写入和求解另按用户授权范围执行。普通 `doctor --json`、已导出 CSV/Touchstone、日志和 fake 测试可在沙箱内执行。

Windows 非交互 Python 从第一个进程起使用[后台启动脚本](../../keysight-ads-simulation/scripts/invoke_hidden.ps1)。按所选仓库或插件解析脚本，保留工作目录、独立参数、输出、错误和退出码；长任务继续跟踪原进程或任务。交互终端只在用户要求时显示，CST 诊断窗口保持可见。以下为仓库根目录下的离线检查：

```powershell
& .\skills\keysight-ads-simulation\scripts\invoke_hidden.ps1 -Executable .\.venv\Scripts\python.exe -ArgumentList @('-m', 'cst_solver', 'doctor', '--json')
exit $LASTEXITCODE
```

ADS 仿真、扫参和读结果默认后台运行。需要桌面时执行[单 Main 规则](../../keysight-ads-simulation/references/ads-agent-bridge.md#one-main-per-task)。同一任务沿用原会话，按工作区完整路径复用 Main。切换前核实旧会话归属、未保存编辑及仿真状态，安全退出并核实后再开。遇到阻塞保留现场，禁止换会话名重复启动。

## 任务入口

常见天线与馈电过渡在选型或首次建模前，先按 [Antenna Magus 检索与尺缩](../../../docs/guides/antenna-magus.md) 查标题、标签、原始结构图和频率参数，按用户指定的材料、板厚、金属厚度和馈电约束复核候选。已有明确图纸或原工程时以其为准。

同一拓扑仅改变参数做多组仿真（如“分别跑 50、100、150 µm，其他条件保持一致”），即使用户没写扫参，也先读[参数研究](../../cst-parameter-study/SKILL.md)。默认单工程 CST 原生 Parameter Sweep，建模前确定扫描轴和联动公式。

新建可复用脚手架先查 `cst scaffold list` 和 `cst scaffold describe KIND`。
用 `cst init KIND DIR --template NAME` 初始化新目录，按项目 README 修改输入并运行
`--summary`。可选 model、sweep、analysis、project，详见[离线示例](../../../docs/guides/api-discovery.md#可复用脚手架)。
查询签名先用 `cst api QUERY --brief`，需要单位、示例等细节时去掉 `--brief`。

不确定某个操作的函数名、参数或所属会话路由时，查[API 快速发现](../../../docs/guides/api-discovery.md)：
用 `cst_automation.discovery.describe_api` 或 `python -m cst_automation api QUERY` 查询安装库真实签名、前置条件和证据边界，再用 Python API 或所属会话 CLI 执行。
共享会话身份、request ID、阶段和恢复约定集中在[会话技能](../../cst-sessions/SKILL.md)，场景技能只补充本场景输入、输出与验收。
查询不连接 CST；源码具备某方法也不代表运行中的 worker 已支持它。

优先使用已有 API、所属会话和日志或结果文件。导出场数据和三维模型图直接走[结果技能](../../cst-results/SKILL.md)。只需检查当前窗口外观、原理图布局、已显示结果或弹窗时，使用[只读窗口截图](../../../docs/guides/window-snapshots.md)，查看一次返回的 PNG；不为截图启动 Computer Use、枚举控件树或切换 quiet mode。只有需要打开未显示的对话框、切换页面或操作控件且 API 无法完成时，才使用 Computer Use，集中完成后返回 API 流程。截图是视觉证据，精确参数与数值验收仍从 API 或数据读取。

| 当前请求 | 首选技能 | 何时追加 |
|---|---|---|
| 三维结构示意图、装配预览、剖切和局部特写 | [三维示意图](../../cst-blender/SKILL.md) | 同版重绘优先查项目 viewsets，已有场景直接复用，参数图可回退 Python。二维图走[绘图](../../cst-figures/SKILL.md)。 |
| 整机展开、分件讲解和芯片特写 GIF | [Blender 爆炸动画](../../cst-blender/SKILL.md) | 复用静态分件与毫米位移，先审分镜，再渲染和检查循环。 |
| 复用 .blend、三维爆炸图、局部放大、只换指定材质 | [Blender 场景复用](../../cst-blender/SKILL.md) | 直接后台打开，核对分件和相机，另存并重开。 |
| 已有 CST 三维实体转 Blender、分件 STL 或 .blend | [CST 到 Blender](../../cst-blender/SKILL.md) | 使用所属会话副本，按组件、材料及全局毫米坐标重开核验。 |
| 查看当前 CST 窗口、原理图布局或可见弹窗 | [诊断：只读截图](../../cst-diagnostics/SKILL.md) | 使用已核实 PID/创建时间和 HWND 截一张图；仅在确需导航或控件操作时追加 Computer Use。 |
| 复评可重构超表面接触、两态幅相、功率或宽带/PB 结论 | [超表面复评](../../cst-metasurface-review/SKILL.md) | 读取当前问题对应的几何或结果证据；修改工程、启动求解分别进入对应技能。 |
| 把二极管集总加载换成物理端口，在原理图接回器件并扫结构参数 | [超表面场路联合](../../cst-metasurface-cosimulation/SKILL.md) | 完整加载 S 矩阵逐工况导出；需要场图时单独核对场基和加载态权重。 |
| 读取已导出 CSV、Touchstone 或工程里的已有曲线 | [结果读取](../../cst-results/SKILL.md) | 从已有数据得到请求的数值或曲线；读取活动工程时追加所属会话。 |
| 把已保存的 EM 扫参逐点导出为 Touchstone | [结果导出](../../cst-results/SKILL.md) | 交付各正 Run ID 的文件和参数清单，核对端口、频率轴及复数矩阵。 |
| 给 3D 工程或 Design Studio Post 任务添加内置 Result Template，例如自动 Touchstone Export | [结果模板配置](../../cst-result-templates/SKILL.md) | 按目标选 3D 或 DS 设置；仅配置时止于模板保存重开的回执。 |
| 单次运行已有、已审阅的 EM 工程 | [EM 仿真](../../cst-simulation/SKILL.md) | 可直接在宿主运行 `setup(path)`、`app.run()`。已有绑定或在途工作按原身份处理。 |
| 同拓扑多工况、原生扫参、配置服务器扫描或选择逐点控制 | [参数研究](../../cst-parameter-study/SKILL.md) | 准备服务器任务只配置、核对并保存。启动与结果导出有各自入口。 |
| 建模、改几何或材料 | [建模](../../cst-modeling/SKILL.md) | 实际写入用所属会话；真实参数预览经审阅后再分阶段构建。 |
| 创建或替换三维物理端口 | [建模：创建或替换端口](../../cst-modeling/SKILL.md#创建或替换端口) | 核对实际端点、参考面、方向与阻抗，审阅后写入并读回。 |
| 仅读取已有离散端口的有序端点、长度或阻抗 | [离散端口只读检查](../../cst-modeling/SKILL.md#只读检查离散端口) | 从指定工程读取请求字段，报告原生值和缺项。 |
| F 求解器设置、跨多个倍频程、分段扫频或 Automatic 双行采样 | [频域 F 设置](../../cst-f-solver-settings/SKILL.md) | 按本段模型频带核对采样和自适应。批量切换频段追加参数研究。 |
| T 求解器设置、多端口全矩阵、S 参数对称、瞬态宽带或稳态终止条件 | [时域 T 设置](../../cst-t-solver-settings/SKILL.md) | 多端口先规划对称分组和独立激励，再核对 FIT 网格、时间步与 [S 参数收敛检查](../../cst-t-solver-settings/SKILL.md#s-参数收敛检查)。 |
| 选择网格、频率采样或自适应策略 | [网格与频率设置](../../cst-mesh-frequency/SKILL.md#选择或修改设置) | 先确认求解器，再读对应设置。 |
| 检查已有网格告警、自适应记录或残差 | [网格与收敛记录](../../cst-mesh-frequency/SKILL.md#诊断已有网格或收敛记录) | 按告警类型核对该次网格、日志或曲线。 |
| 绑定会话、接续原任务或交接 worker | [持久会话](../../cst-sessions/SKILL.md) | 识别原工程、worker、job 和回执；只有遇到故障才读取对应恢复程序。 |
| 交付正式 CST 工程，关闭、退休或清理本任务的过程工程 | [工程交付与清理](../../cst-project-lifecycle/SKILL.md) | 核验正式文件与依赖，按所属工程的保存、关闭和退休回执确定清理范围。 |
| SDK、许可证、原任务异常、超时或弹窗 | [诊断](../../cst-diagnostics/SKILL.md) | 核对原 job、工程、PID 与日志，遇到弹窗再查窗口归属。需要接续原任务时进入所属会话。 |
| 查看或编辑 CST Design Studio 原理图，补连引脚、改元件属性、移动符号或连接 EM 块 | [Design Studio 原理图](../../cst-schematic/SKILL.md) | 只读时交付请求项；改图后保存并核对位置、连接或属性。 |
| 配置或运行已有 Design Studio 电路任务，包括静态 SP、瞬态场路联合、CST 原生 HB | [电路任务与场路联合](../../cst-circuit/SKILL.md) | 仅配置时止于保存和读回。常规 HB 验证用 ADS，启动 CST HB 需明确请求。 |
| 固定 RF 载波，比较不同泵频、泵幅或偏置下的电场图 | [固定载波场重构](../../cst-circuit/SKILL.md#固定载波场重构) | 线性三维模型和端口定义相同时复用 CST 单端口复数场，从各工况 ADS HB 结果取入射波。 |
| 创建、打开或编辑 ADS 原理图，把静态参数复制到 HB 供手调 | [ADS 原理图](../../keysight-ads-schematic/SKILL.md) | 核对目标 cell、保存值和网表。要求打开窗口时追加桌面 API 章节。 |
| 配置或运行 ADS DC、SP、HB、原生扫频或优化 | [ADS 电路仿真](../../keysight-ads-simulation/SKILL.md) | 仅配置时止于控制器和网表核对；运行时核对本次日志、数据集及完整扫描轴。 |
| 读取已有 ADS `.ds`、提取曲线、生成或打开 `.dds` | [ADS 结果与显示](../../keysight-ads-results/SKILL.md) | 读数止于已保存的数据；要求原生显示窗口时追加窗口核验。 |
| ADS LineCalc、物理版图、Momentum/RFPro、DRC、Gerber/Drill | [ADS 版图与制造](../../keysight-ads-layout/SKILL.md) | 按尺寸、版图、EM 配置或求解、制造文件选择相应章节。 |
| ADS 启动异常、许可错误、`fopen(NULL)`、Get Started 弹窗或 exit hangs | [ADS 故障诊断](../../keysight-ads-simulation/references/troubleshooting.md) | 按现象读取对应诊断章节；使用 Agent Bridge 时查[桥接说明](../../keysight-ads-simulation/references/ads-agent-bridge.md)。 |
| 设置标量磁导率、复磁导率张量或旋磁铁氧体 | [磁导率与旋磁材料](../../cst-modeling/references/model-operations.md#磁导率与旋磁材料) | 按材料模型核对频率单位、坐标轴、损耗符号和偏置方向。 |
| 二极管建模、接口、极性、偏置 | [二极管加载](../../cst-diode-loading/SKILL.md) | 做性能评估时追加表征。 |
| 工况、指标、逐管电压或性能结论 | [器件表征](../../cst-device-characterization/SKILL.md) | 非线性驱动或工作点评估交付实际 VAK(t)；固定 RLC 两态按超表面复评限定结论。 |
| PCB、封装爆炸图或分层装配图 | [绘图](../../cst-figures/SKILL.md) | 从层叠数据离线出图。实际建模按[同层实体合并](../../cst-modeling/references/geometry-review.md#同层实体合并)检查 Add。 |
| 几何预览与科研图 | [绘图](../../cst-figures/SKILL.md) | 使用实际参数和结果；输出图片本身不授权工程变更。 |
| 单管同工程静态 SP，或将指定工况的已加载两端口矩阵导出为 S2P | [单管静态 SP 与 Touchstone](../../cst-single-diode-static-sp/SKILL.md) | 按配置、运行、读取已有 SP 或验证自动导出选择章节。 |
| 指定 CST → ADS 交接或联合 SP/HB 测试台 | [场路交接](../../../docs/guides/cosimulation_handoff.md) 或 [测试台接线](../../keysight-ads-simulation/references/nonlinear-rf-workflows.md#joint-sp-and-hb-testbench) | 按实际请求选择操作。 |
| 实际工程中遇到可复用缺陷或获得实机证据 | [现场验证](../../cst-in-situ-validation/SKILL.md) | 在当前授权内修复、脱敏记录；额外专项求解需另有任务依据。 |

## 跨阶段提交

同参数对照或“基于上一版修改”使用[候选证据与连接图](../../cst-sessions/references/candidate-comparison.md)。从 ADS 数据集提取双向载波用[已有 ADS 数据](../../keysight-ads-results/SKILL.md)。T 求解器镜像分组查[物理端口映射及保存后复核](../../cst-simulation/references/sparameter-mirror.md)。固定载波下多个工况的空间场可用[基场导出与复波合成脚本](../../cst-circuit/references/fixed-carrier-field.md)。

跨轮建模、EM→HB、优化或中断恢复，从工程工作目录的 [workflow.json 与检查器](../../cst-sessions/references/workflow-checkpoint.md)恢复身份、要求、输入及证据；用户纠正后先更新，再由调用方在依赖阶段提交前执行一致性检查。已绑定的参数→EM→HB 工程还执行[服务提交和 worker 执行检查](../../../docs/guides/workflow_enforcement.md)。只有当前输入的实际证据可放行下一阶段。简单文件读取及已有工程的单次 EM 不强制建立这套跨轮清单。
