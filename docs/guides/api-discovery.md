# 从任务找到 SKILL、Python API 与所属会话

执行链为 **SKILL → API 发现 → Python API / 所属会话 CLI → 原 worker**。
先从[技能索引](../../skills/README.md)选择交付物，只读取当前技能和本阶段引用，再查询具体接口。
发现功能不启动 CST、worker 或工程，不代替授权、参数预检或原生验证。

## 可复用脚手架

`cst` 和 `python -m cst_automation` 都支持以下离线命令。Windows 非交互进程使用
[后台启动器](../../skills/README.md#执行环境)，例如在仓库内执行

```powershell
$run = '.\skills\keysight-ads-simulation\scripts\invoke_hidden.ps1'
$py = '.\.venv\Scripts\python.exe'
& $run -Executable $py -ArgumentList @('-m','cst_automation','init','model','work/line','--template','microstrip')
if ($LASTEXITCODE) { throw '初始化失败' }
& $run -Executable $py -ArgumentList @('work/line/model.py','--summary')
exit $LASTEXITCODE
```

| 初始化命令 | 编辑后运行 | 生成内容 |
|---|---|---|
| `cst init model line --template microstrip` | `python model.py --summary` | 微带线参数、等比例预览、阶段输入与计划 |
| `cst init model cell --template periodic-cell` | `python model.py --summary` | 周期单元，先设置周期边界及背景空间，再配置两面 Floquet 端口 |
| `cst init sweep states --template two-state` | `python sweep.py --summary` | 同步切换的独立状态序列，每行一个工况 |
| `cst init sweep grid --template grid` | `python sweep.py --summary` | 独立轴的笛卡尔积、原生序列描述及预期工况 |
| `cst init analysis plots --template sparameter` | `python analyze.py --summary` | 多工况 CSV、幅相、带宽、谐振点、SVG 对比图和报告 |
| `cst init project run --template workflow` | `python project.py --summary` | 阶段清单、缺失记录、历史摘要。用 `--status` 查原会话 |

`cst scaffold list` 列出模板。`cst scaffold describe sweep` 查看输入输出。省略目录时用类别名，
已有目录不覆盖。安装匹配版本的 Python 包后在生成目录运行脚本。模型的
`model.py` 是 `generate` 源码，改参后重新生成并审阅真实预览，再按[原任务](task_cli.md)提交。
扫参可用 `--manifest PATH` 离线匹配已导出参数。只有显式 `--export-project` 才读已保存的
原生 CST 结果，须使用有许可证的宿主并遵循原工程归属。匹配参数不会自动确认收敛。
示例参数与合成 CSV 仅演示格式。项目清单不存凭据，不启动 worker，也不会重放任务。

## 离线查询

`cst api 扫参 --brief` 返回真实签名、用途类别和已登记的前置条件。
`cst api check_cases --brief` 和 `cst api check_workflow --brief` 返回相对仓库或插件根目录的脚本入口。

```powershell
python -m cst_automation api "CSV report"
python -m cst_automation api "setup.create_floquet_port" --limit 5
python -m cst_automation api "owned session"
python -m cst_automation api "S export"
```

```python
import cst_solver
from cst_automation.discovery import describe_api

print(cst_solver.__file__)  # 安装库路径与插件文档版本分别核对
help_result = describe_api("CircuitResult.export_touchstone_sweep", limit=5)
```

返回真实签名、实现模块和说明；场景元数据注明单位、最小示例、前置条件、输出、
证据等级、动作类型、worker 要求和常见错误。尚未整理的元数据明确未知，不能推测。
`truncated=true` 时缩小查询。查询支持类方法与登记的模块函数；未匹配不证明整个库没有该功能。
`session_model_api_allowed=true` 只说明当前安装版本的白名单，不代表存活 worker 已加载新版。
不要为发现签名而实例化 `setup`。Windows 非交互 Python 使用[后台启动器](../../skills/keysight-ads-simulation/scripts/invoke_hidden.ps1)。

## 场景与执行入口

| 当前交付 | 主技能 / Python API | 执行与验收边界 |
|---|---|---|
| 安装诊断、接口发现 | [诊断](../../skills/cst-diagnostics/SKILL.md)；`diagnose_environment(probe=False)`、`describe_api` | 离线结果不证明 SDK 导入、许可证或求解可用。 |
| 已显示窗口、原理图或弹窗 | [窗口截图](window-snapshots.md)；`window_capture.list_windows/capture_window` | 核实 PID、创建时间和 HWND 后单次截图；不连接 SDK、不切换页面。 |
| 材料、实体、布尔、坐标、边界、物理端口 | [建模](../../skills/cst-modeling/SKILL.md)；`setup` 方法 | 所属会话 `model_api` 显式白名单；整批校验、已审阅实际参数和摘要。 |
| 周期边界、Floquet 端口 | `boundary/set_boundary`、`create_floquet_port` | 属于 `model_api`；使用 Zmin/Zmax，先配置边界，保留另一面并核对实际模式与极化。 |
| 网格、频率与求解器设置 | [网格与频率](../../skills/cst-mesh-frequency/SKILL.md)；`configure_tetrahedral_mesh/configure_fd_frequency/configure_fem_solver/configure_time_solver` | 同一 `model_api`，配置保存与求解分开验收。 |
| 同拓扑多组参数仿真 | [原生扫参](../../skills/cst-parameter-study/SKILL.md)；`cst api 原生扫参` | 同一工程检查序列，获准后用 `solve` 带 `sweep_config_job_id` 启动。 |
| 配置两态或多点扫描 | [参数研究](../../skills/cst-parameter-study/SKILL.md)；`configure_sweep/configure_discrete_sweep` | 会话 `configure_sweep` 或允许的 `model_api`；配置不授权启动。 |
| 运行已审阅工程 | [EM 仿真](../../skills/cst-simulation/SKILL.md)；`setup.run/run_checked` | 已绑定工程走原会话 `solve`；脱离聊天运行使用持久 worker / 独立后台进程。 |
| 提交、状态、恢复 | [会话](../../skills/cst-sessions/SKILL.md)；`SessionManager.submit/status/job/request_status/resume` | 原 root/reference、project、request ID；超时先查原回执，未知写入不得重放。 |
| 已保存 EM 曲线与逐 Run Touchstone | [结果](../../skills/cst-results/SKILL.md)；`Result.get_run_ids/read_s_parameter/export_touchstone_sweep` | 正 Run ID 与参数匹配；`RunService.result` 仅是任务摘要，不是任意结果树读取器。 |
| 复数场、模型图片 | `setup.export_complex_field_ascii/capture_model_view_png` | 会话专门操作，要求 `model3d-export-v1`；不是 `model_api`。 |
| CSV 分析、报告 | `recipes.analyze_s_parameter_file`；`analysis.read_series_csv/analyze_series`、`reporting.export_report` | 频率 GHz，判据 dB；摘要、源 hash、产物路径返回，完整数组落盘。不能产生新仿真证据。 |
| Design Studio 原理图 | [原理图](../../skills/cst-schematic/SKILL.md)；`app.circuit` | 所属会话 `circuit`，核对工程、实际引脚、连接和保存。 |
| 二极管端口化、结构扫描与加载 S | [超表面场路联合](../../skills/cst-metasurface-cosimulation/SKILL.md)；`CircuitAPI.run_parameter_study`、`StudyResult.export_touchstone_sweep`、`CircuitResult.export_touchstone_sweep` | 同一 worker，要求 `circuit-parameter-study-v1` 且满足原契约；每个几何点自身 EM→加载 DS 完整矩阵，归档 case 与原生正 Run 分开。 |
| 结果模板 | [结果模板](../../skills/cst-result-templates/SKILL.md)；`templates.write_schematic_sp_audit_template` 或原生注册 API | 离线生成、原生绑定、执行、输出与源矩阵一致分别验收；SP 首次绑定沿已验证 UI 路径。 |
| 两态/PB/超表面性能复评 | [超表面复评](../../skills/cst-metasurface-review/SKILL.md) | 固定 RLC 两态不自动进入 HB/VAK(t)；功率、相位、收敛与性能有各自证据。 |
| ADS 原理图、HB 或版图 | [ADS 场景](../../skills/README.md#任务入口) | 使用对应 ADS 技能指定的宿主接口和许可证；CST 插件不证明 ADS 已连接。 |

## 同一 worker 与错误恢复

插件、安装库、存活 worker 是三个独立状态。所属会话 CLI 与 `SessionManager`
调用同一服务校验：会话凭据、工程摘要、request/stage ID、工作流版本和 worker 能力。
不能为补一条路由另开连接、改用临时 `RunService` 或绕过受保护工程。

```powershell
python -m tpc_service.sessions --root ABS_ROOT --reference ABS_REFERENCE status
python -m tpc_service.sessions --root ABS_ROOT --reference ABS_REFERENCE request --request-id ORIGINAL
python -m tpc_service.sessions --root ABS_ROOT --reference ABS_REFERENCE job --job-id ORIGINAL_JOB
```

`request` 只查既有回执，不启动 worker。`not_found` 不能证明重试安全；先检查原进程、
启动意图及现场。结构化失败中的 `stage/submission_state/next_step` 指导后续查询，
不能因客户端超时就换 request ID 再提交。具体恢复见[会话指南](conversation_sessions.md)。

旧协议工具已移除；逐项替代见[迁移表](mcp-migration.md)。不需要安装协议 SDK、
启动服务器或修改全局客户端配置。减少重复说明与大数组返回可缩小上下文，
但没有实测调用记录时不报告 token 节省比例。
