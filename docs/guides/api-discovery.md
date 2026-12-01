# 从任务找到 SKILL、Python API 与 MCP

先按[技能索引](../../skills/README.md)选择当前交付物，再定位下面的接口。
默认使用 **SKILL → Python API / 所属会话 CLI**。SKILL 决定场景、输入和验收方式；
Python API 执行操作；MCP 是可选的客户端适配层，不是建模、扫参或导出的前置依赖。
会话所有权、队列与工作流校验属于服务层，CLI 和 MCP 共享它们。
不需要给每个 Python 方法再增加一个同名 MCP 工具。

减少上下文时只读当前主技能及本阶段引用，再按方法名查询签名；避免一次性加载全部技能、
工具定义或完整结果数组。MCP 的描述、调用参数和返回值也会占用上下文，是否节省 token
取决于客户端如何加载工具及任务的调用次数，不能给出统一比例。需要跨客户端工具接入时
再启用 MCP 扩展；不使用 MCP 时无需启动服务器或安装 `mcp` 可选依赖。

## 快速查询

Python 中直接调用下面的 `describe_api`。选择 MCP 路线时，`get_capabilities({})` 的
`api_discovery` 返回本进程实际工具、读写提示以及是否启用了会话和电路扩展。
按方法名查询，例如：

```json
{"query": "setup.create_floquet_port", "limit": 5}
```

把该参数传给 `get_api_help`，取得当前安装库的真实签名、说明、实现模块及
`session_model_api_allowed`。也可以搜索 `boundary`、`lumped`、
`Result.export_touchstone_sweep` 或 `SessionManager.submit`。
返回数目有限；`truncated=true` 时用更具体的方法名缩小范围。

同一运行库的离线 Python 查询不需要实例化 `setup`：

```python
import json
import cst_solver
from cst_automation.discovery import describe_api

print(cst_solver.__file__)  # 核对实际加载的库，避免误用插件内文档的版本
print(json.dumps(describe_api("Result.get_run_ids"), ensure_ascii=False, indent=2))
```

Windows 下按[隐藏启动器](../../skills/keysight-ads-simulation/scripts/invoke_hidden.ps1)
执行非交互 Python。查询只导入普通 Python 模块，不加载 CST SDK、不建立工程或 worker。
它覆盖 `setup`、`Result`、`CircuitAPI`、`CircuitResult`、`StudyResult`、`RunService`、`SessionManager`；未匹配不等于整个库没有
该功能。模块级数据处理函数继续按下面的表查找。

## 场景与接口对应

| 当前任务 | 主技能 | Python 入口 | MCP 入口及边界 |
|---|---|---|---|
| 查安装环境或查方法参数 | [诊断](../../skills/cst-diagnostics/SKILL.md) | `diagnose_environment(probe=False)`；`describe_api(...)` | `get_capabilities` / `get_api_help`，均离线；不证明许可证或实机可用。 |
| 查看已显示的 CST 窗口、原理图布局、结果图或弹窗 | [只读窗口截图](window-snapshots.md) | `cst_solver.window_capture.list_windows` / `capture_window`；同模块 CLI | 无 MCP/会话路由；按已核实 PID、创建时间和 HWND 从桌面截取 PNG，不连接 SDK、不重启 worker、不操作窗口。模块级函数不在上述类 API 查询范围内。 |
| 改材料、实体、布尔、坐标、边界、物理端口 | [建模](../../skills/cst-modeling/SKILL.md) | `setup` 方法；[几何 API 表及参数语义](../../skills/cst-modeling/references/api-selection.md) | 会话扩展的 `submit_cst_session_operation(operation="model_api")`；只接受显式白名单，提交实际调用参数和已审阅摘要。 |
| 周期单元与 Floquet 设置 | [建模](../../skills/cst-modeling/SKILL.md) + 超表面领域技能 | `boundary` / `set_boundary`；`create_floquet_port("Zmin" / "Zmax", ...)` | 已纳入 `model_api`；整批先校验参数。边界需先配置，不能用数字端口编号，不重置另一面；实际极化/模式仍需核对。 |
| 设网格、频率、FEM/时域求解器 | [网格与频率](../../skills/cst-mesh-frequency/SKILL.md) | `configure_tetrahedral_mesh`、`configure_fd_frequency`、`configure_fem_solver`、`configure_time_solver` | 同一 `model_api` 通道；配置保存与求解是不同操作，需核对所属 worker 能力。 |
| 配置两态/多点扫描，不启动 | [参数研究](../../skills/cst-parameter-study/SKILL.md) | `configure_sweep`、`configure_discrete_sweep` | 会话 `configure_sweep` 或适用的 `model_api` 方法；不因配置成功就开始求解。 |
| 求解已有已审阅工程 | [EM 仿真](../../skills/cst-simulation/SKILL.md) | `setup.run()` / `run_checked()`；`RunService.submit("solve", ...)` | 通用 `run_simulation` 是进程内服务队列；所属会话用 `solve`。要求脱离聊天运行时使用持久 worker/独立后台进程。 |
| 接续已绑定会话与原任务 | [持久会话](../../skills/cst-sessions/SKILL.md) | `SessionManager.status`、`job`、`submit` | `get_cst_session`、`get_cst_session_job`、`submit_cst_session_operation`；沿原引用，不重放未知写入。 |
| 读取工程中已保存曲线或导出每个 Run 的 Touchstone | [结果](../../skills/cst-results/SKILL.md) | `Result.get_run_ids`、`read_s_parameter`、`export_touchstone_sweep` | `get_results` 只读服务 job 摘要，并非任意原生结果树读取器；原生结果按 Result API 或所属会话的专门操作读取。 |
| 导出复数场或三维模型图 | [结果](../../skills/cst-results/SKILL.md) | `setup.export_complex_field_ascii`、`capture_model_view_png` | 会话专门操作 `export_complex_field_ascii` / `capture_model_view_png`，不是 `model_api`；要求 `model3d-export-v1` worker。 |
| 分析已导出的 S 参数 CSV | [结果](../../skills/cst-results/SKILL.md) | `cst_automation.curves.contiguous_bands`、`find_resonances` | `analyze_s_parameters`；显式选择 `metric`，频率 GHz、幅度 dB。`export_report` 写报告，不能生成新仿真证据。 |
| 编辑 Design Studio 原理图 | [原理图](../../skills/cst-schematic/SKILL.md) | `app.circuit` 对应方法 | 会话 `circuit` 或显式电路扩展；电路扩展与会话扩展分别启用。 |
| 二极管位置端口化，在原理图加载并扫描 3D 结构 | [超表面场路联合](../../skills/cst-metasurface-cosimulation/SKILL.md) | `CircuitAPI.run_parameter_study`；`StudyResult.export_touchstone_sweep`；保存原生正 Run 用 `CircuitResult.export_touchstone_sweep` | 默认所属会话 CLI；MCP 可选。归档快照与原生 Run 导出分别核对；场重建是独立步骤。 |
| 生成可导入 CST 的 Python SP 审计模板 | [Python 模板](../../skills/cst-result-templates/references/schematic-sp-audit.md) | `cst_automation.templates.write_schematic_sp_audit_template` | 离线生成，无需 MCP。标准 Touchstone 优先原厂模板；SP Python 首次绑定仍走已验证的 UI 流程。 |
| 注册内置结果模板 | [结果模板](../../skills/cst-result-templates/SKILL.md) | [模板配置 API](../PUBLIC_API.md) | 电路扩展 `add_builtin_result_template` 等；配置注册不等于已经执行导出。 |
| 二极管/PB/超表面两态设计与性能判断 | [超表面复评](../../skills/cst-metasurface-review/SKILL.md)，按需追加[二极管加载](../../skills/cst-diode-loading/SKILL.md) / [器件表征](../../skills/cst-device-characterization/SKILL.md) | 领域代码组合通用几何、RLC、周期边界和结果 API | 无默认“自动设计超表面”工具；固定 RLC 两态不自动进入非线性 VAK(t)/HB。领域规则不能由通用 solver 返回值替代。 |
| ADS 原理图、HB 或版图 | [ADS 场景入口](../../skills/README.md#任务入口) | 对应 ADS 技能指定的宿主接口 | `cst_mcp` 不是 ADS MCP 服务器；CST 技能插件不代表 ADS API 已连接。 |

## 显式启用与实际可用性

默认 `python -m cst_mcp` 注册通用工具。附加 `--enable-sessions --session-root <绝对路径>`
启用所属会话工具；`--enable-circuit` 启用电路扩展。`--check` 只输出能力报告并退出。
启用会话扩展会创建指定 session 根目录，但不会启动 CST；普通 API 查询不创建目录。
完整启动和项目级设置见[会话指南](conversation_sessions.md)。

查询反映 **MCP 当前进程的源码和注册状态**。磁盘源码更新不升级已运行 worker；
`session_model_api_allowed=true` 仅表示方法在该版本白名单中，不代替 worker 能力、
参数预检、几何审阅或实机验证。无会话工具时使用所属会话 CLI；不为了补一条路由
另开连接或静默切回进程内队列。

插件安装、Python 运行库、MCP 启动配置及当前 worker 是四个独立状态。
[插件指南](codex-plugin.md)说明安装核对；[公共协议](../PUBLIC_API.md)说明输入结构与兼容边界。
本页负责定位，实际操作仍读所选技能的对应章节。

周期边界、Floquet、三维线、WCS、单位和扫描的旧脚本迁移，参见
[CST 2026 兼容性说明](cst2026-compatibility.md)。发现方法存在后仍需核对这些参数语义。
