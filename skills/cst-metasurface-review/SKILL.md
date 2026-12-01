---
name: cst-metasurface-review
description: 复评 CST 可重构超表面单元的几何连通、PIN/HEMT 实际加载、两态幅相、功率去向与收敛证据；用于解释优化为何失效、比较候选或审查宽带/PB 结论。普通曲线提取用 cst-results，实际改模用 cst-modeling。
---

# 超表面设计复评

将“结构正确、求解完成、数值收敛、性能达标”分别判断。本技能面向已有设计和结果的复评；读取历史运行记录不会启动、续接或重算任务。

## 从当前问题进入

| 用户问题 | 本轮读取 | 对应执行入口 |
|---|---|---|
| 槽、接触、通孔、偏置或材料改动是否正确 | [几何与器件检查](references/design-checks.md) | [cst-modeling](../cst-modeling/SKILL.md)，查实际 Python 签名与所属会话路由 |
| 两态是否达标、为何插损仍大、候选如何比较 | [结果与机理判断](references/results-review.md) | [cst-results](../cst-results/SKILL.md)，需要时追加已有网格/收敛记录 |
| 参数扫描是否重复、场是否属于该 run | 结果引用中的“结果身份”和“停止与续接” | [cst-parameter-study](../cst-parameter-study/SKILL.md)、[cst-sessions](../cst-sessions/SKILL.md) 的对应阶段 |
| 是否证明 PB 相位、HEMT 模型能否等效 | 结果引用中的“极化”和设计引用中的“HEMT” | 只检查已给出的物理与结果证据；不自动进入新求解 |

先记录目标频带、入射条件、指定反射/透射通道、幅度与相位门槛、状态定义，以及用户本轮要求的动作。阈值来自当前任务；某个旧工程的 32–38 GHz、−3 dB 或器件尺寸不是通用默认值。

若复评后还明确要求改变二极管模型、接口或偏置，转入 [cst-diode-loading](../cst-diode-loading/SKILL.md) 的对应场景；若明确要求实际求解，转入 [cst-simulation](../cst-simulation/SKILL.md)。不因完成复评而自动进入这些写入或求解阶段。

## 快速找到 API

优先用[API 发现入口](../../docs/guides/api-discovery.md)查询方法签名与会话白名单。普通导入和 `inspect.signature` 可离线检查接口，**不要为发现方法而实例化 `setup`**。先核对 `cst_solver.__file__`，避免把插件文档版本当作运行库版本。

| 需求 | 可发现入口 | 验证边界 |
|---|---|---|
| 几何、参数、布尔、材料、端口 | [API 操作选择表](../cst-modeling/references/api-selection.md)及 `cst_solver.setup` 实际方法 | 既有 API 通过所属会话 `model_api` 的显式白名单调用；没有路由不等于没有 Python API |
| 已保存曲线及显式 run | `from cst_solver import Result`；[结果 API](../../docs/packages/cst_solver.md#result-access) | 保存结果可读不证明本轮求解或当前三维模型对应历史 run |
| 连续合格带、采样谐振 | `cst_automation.curves.contiguous_bands`、`find_resonances` | 按保存频点计算；不把插值网格当独立求解频点 |
| 服务能力和任务 | [API 发现](../../docs/guides/api-discovery.md)、[所属会话](../cst-sessions/SKILL.md)及[公共契约](../../docs/PUBLIC_API.md) | 安装库接口、worker 能力与任务状态分别核对；发现结果不证明运行中的 worker 已升级 |

## 复评输出

用可核对的来源支持每项结论：工程/文件、run、实际参数与状态、树路径、单位和数值设置。结果文件不完整时限定结论，不补造监视器、另一态或收敛记录。

优先交付本次问题的结论、关键数字和证据位置；若涉及优化，附“改善项 / 退化项 / 未验证项 / 本分支停止条件”。绘图使用真实数据，并附可复现源码。对本机实机验证，在用户指定的新任务目录运行，保留源模型；已有导出文件足够回答时无需连接 CST。
