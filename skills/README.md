# CST 与 ADS 技能索引

## 完整阅读规则

先选一个主技能，读完 SKILL.md 和当前操作的必读章节。链接按条件追加。截断时连续补齐，压缩后若只剩摘要，恢复原文和当前要求再提交模型写入或求解。记录首次选用的技能路径，仓库维护用根目录 skills，安装版用插件自带技能。

## 任务入口

- 常见天线或馈电过渡的选型、参考图和尺寸初值，先查 [Antenna Magus 专业版结构图和示例参数](../docs/guides/antenna-magus.md)。优先采用频段匹配的原参数，有其他频段的参考尺寸时给尺缩初值。仅有图纸时保留尺寸符号并核对数值来源。
- 三维结构示意图、已有场景、爆炸图、局部特写和 GIF 直接读 [Blender](cst-blender/SKILL.md)。同版重绘优先查项目 viewsets。
- 二维结构、层表、科研图读[绘图](cst-figures/SKILL.md)。
- 求解器设置建议按[频域 F](cst-f-solver-settings/SKILL.md)或[时域 T](cst-t-solver-settings/SKILL.md)选择。F 跨多个倍频程时先评估分段和 `fmin`、`fmax` 联动。
- 其他任务及涉及原生操作的步骤先读[详细任务分派](cst-sessions/references/task-routing.md)。新建 MWS 用[建模计划](../docs/guides/model_flow.md)和[后台任务](../docs/guides/task_cli.md)。同拓扑仅改参数先读[参数研究](cst-parameter-study/SKILL.md)。

## 执行环境

Windows 非交互 Python 从首进程用[后台启动器](keysight-ads-simulation/scripts/invoke_hidden.ps1)。离线绘图可在沙箱内完成。首次原生 CST 或 ADS 命令使用有许可证的宿主，指定 `sandbox_permissions="require_escalated"`，按[执行环境](cst-sessions/references/task-routing.md#执行环境)核对。原生写入或求解按当前授权执行。

Windows 上通过 CST SDK 打开、保存或另存工程前，先执行[工程路径检查](cst-sessions/SKILL.md#windows-工程路径)，防止中文路径写成乱码。

## 跨阶段提交

涉及跨轮建模、场路交接、接续或优化时按[跨阶段提交](cst-sessions/references/task-routing.md#跨阶段提交)核对。
