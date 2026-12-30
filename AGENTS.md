# 仓库工作约定

## 开始任务

先读[技能索引](skills/README.md)，再读完所选技能和当前操作的必读引用。截断须连续补齐；压缩后只剩摘要时恢复全文与当前要求，再提交依赖的模型写入或求解。技能统一维护在仓库根目录 `skills/`。

## 开发与发布

- 本库负责通用 CST 建模、仿真、结果、任务服务和诊断。保持 `cst_solver`、`tpc_service`、`cst_automation` 公共接口；共享数据、报告和发现 API 放在 `cst_automation`。通用包禁止导入 `mesh_grid`、`topo_modeler`、`topo_templates`、`tpc_toolkit`、`em_enclosure`。
- 普通 Python 导入保持离线，真实操作才加载 CST 自带的 SDK。`cst` 不列为 PyPI 依赖。跨包协议变更先更新 [PUBLIC_API.md](docs/PUBLIC_API.md)，service handler 显式注册。
- 用本仓库 `.venv` 或隔离测试目录。迁移源 `TPC` 严格只读。不得修改相邻仓库、公共 Python 或用户全局 MCP 配置。备份、构建、测试和开发产物留在仓库，`work/` 忽略且不发布。
- 通过测试后由主会话直接提交并推送到 `main`，本轮不创建 PR；其他分支须用户另行指定。离线测试、构建和发布见[贡献指南](CONTRIBUTING.md)，实机验收范围以[验证记录](docs/VALIDATION.md)为准。

## 工程操作

- 选择求解器设置时，按[频域 F](skills/cst-f-solver-settings/SKILL.md)或[时域 T](skills/cst-t-solver-settings/SKILL.md)读取建议。F 求解跨多个倍频程时先评估同工程分段，用 `fmin`、`fmax` 成对切换。
- 同拓扑只改参数、分别仿真多个取值时，先读[参数研究](skills/cst-parameter-study/SKILL.md)。默认一个参数化工程执行 CST 原生扫参，按实际参数与正 Run ID 验收，不按取值重复建模。

- 新建和重建 CST 模型默认参数化。先定义带说明和单位的设计量及 `fmin`、`fmax`，用 `set_frequency_range("fmin", "fmax")` 设置模型频带。几何、装配和端口保留参数引用，按[参数引用检查](skills/cst-modeling/references/geometry-review.md#提交前检查参数引用)审阅固定数值。已有模型沿用原参数依赖。
- 本机首次原生 CST 或 ADS 命令就在有许可证的宿主运行，Codex 命令指定 `sandbox_permissions="require_escalated"`。已有工程的单次 EM 也适用。Windows 非交互 Python 从首进程起用[后台启动脚本](skills/keysight-ads-simulation/scripts/invoke_hidden.ps1)，保留输出、错误、退出码及 CST 诊断弹窗。
- 实际 CST 操作默认走[所属会话](skills/cst-sessions/SKILL.md)。每个对话独立绑定引用、worker、DE 和工程目录，会话根固定为本仓库 `work/sessions`。通过同一 `.venv` 的 `tpc_service.sessions` CLI 或 `SessionManager` 调用同一 worker。核对基线、授权及在途任务，按原引用恢复，禁止无 PID 附加、重放未知写入或为重试复制工程。
- 已有工程的单次 EM 可直接在宿主 `setup(path)`、`app.run()`，先查工程及既有任务状态，以日志和实际结果判断。跨轮建模、EM→HB 与优化按[阶段清单](skills/cst-sessions/references/workflow-checkpoint.md)保存和恢复要求，纠正输入后更新，依赖阶段提交前核对。
- 几何写入前按真实参数出预览并等待审阅。依赖阶段分别重建、读取消息、核对产物。遇到弹窗先核对标题、正文、按钮及进程归属。配置、几何、原生读回、实际求解、数值收敛和性能分别给证据。离线通过、超时或关闭弹窗都不能证明求解成功。
- 检查当前可见窗口的外观时，先用[只读窗口截图](docs/guides/window-snapshots.md)，不为单张截图启动 Computer Use 或展开 UIA 控件树；数值与设置仍优先从 API、日志和数据读取。需要实际控件操作时再用 Computer Use，优先将界面操作委派给 `gpt-6.1-terra`，由主会话给出目标、限制并核查结果。若环境不支持则说明限制，在原有权限和确认范围内继续。
- Codex 新建 MWS 默认用[建模计划](docs/guides/model_flow.md)和[后台任务](docs/guides/task_cli.md)，参数和频带保留公式，逐阶段验证后再推进。直接调用 Python 或手动试值允许数值输入。先修源代码，能原位改就复用工程，已确认失败的可丢弃草稿关妥再重建，复用同一 DE。中断后沿用原任务 ID，按原回执接续。
- Codex 默认绑定建模源码和生成函数，单计划启动并持续跟踪。遇到 `needs_repair`，主动查原始报错、修改生成器、重新生成并检查计划，在原设计授权内接续原任务直至通过验收。错误重复或阶段倒退时重新分析，记录新的依据和方法。无需用户预判错误或提供备用计划。
- 结束本任务的废弃草稿或过程工程时，最后一个标签用 `close_project(release_if_empty=true)` 释放本任务空 DE 并核对退出回执。整个会话的 `close` 按用户要求执行。正式交付与依赖核验后，按[工程生命周期](skills/cst-project-lifecycle/SKILL.md)核对路径、退休并清理过程文件。保留状态未知、正式文件、必需依赖及用户要求保留的文件。
