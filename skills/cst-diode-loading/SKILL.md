---
name: cst-diode-loading
description: Use when loading diodes into CST structures or circuits, selecting lumped or physical representations, checking A/K and bias paths, package parasitics, mesh, or nonlinear numerical validity.
---

完整阅读本入口及当前操作要求的引用章节，按[完整阅读规则](../README.md#完整阅读规则)补读和恢复。

# 二极管加载方法

面向开关、调制、混频、整流及其他二极管加载结构。参数来自当前工程；不预设特定器件拓扑、源布局或频段。

先区分模型：固定 ON/OFF 等效 RLC 的线性全波两态，核对实际 R/L/C、接触和状态来源，性能结论限于该等效模型；使用[超表面复评](../cst-metasurface-review/SKILL.md)比较两态。只有涉及真实偏置、非线性驱动、调制或器件工作点的任务，才进入下面的实际端电压、HB/瞬态检查。固定 RLC 结果不能证明真实偏置或非线性性能，也不因缺少 VAK(t) 自动增加电路求解。

1. 明确结、封装与三维结构各自表示的物理部分，先读[加载与接口](references/loading-and-interfaces.md)，列寄生归属表，避免重复计入或遗漏。
2. 核对真实 A/K、端口正负、引脚、参考地、参考面及阻抗，验证偏置与交流回路。需要判断实际偏置或工作点时使用实际 VAK=VA−VK 和电流，不用源值替代。
3. 几何加载按 [cst-modeling](../cst-modeling/SKILL.md)预览审阅。在 Design Studio 中放置二极管、映射 EM 端口和连接 A/K 时，按[原理图编辑](../cst-schematic/SKILL.md)操作。配置或运行电路分析任务时，按[场路联合](../cst-circuit/SKILL.md)操作。接口改变后检查矩阵有效性。
   导入 CAD 后按[实际对象身份核验](references/loading-and-interfaces.md#导入-cad-的身份核验)完成只读映射，再批量写入。
4. 低频/DC、网格、拟合、HB/瞬态和工作点按[数值判断](references/numerical-validity.md)检查；误差与资源预算由当前任务给出。
5. 记录模型来源、参数读回、接口表、运行身份和未验证项。评估受驱动或非线性器件性能时，交付实际端电压/电流，并将 VAK(t) 曲线与对应指标图一起交付；指标与选图用 [cst-device-characterization](../cst-device-characterization/SKILL.md)。

加载成功、偏置建立、数值充分和器件性能分别判定。分析已有结果时不新增求解，数据不足就列缺项。
