---
name: cst-f-solver-settings
description: CST 频域 F 求解器设置建议。用于跨多个倍频程的宽带分段、用 fmin 和 fmax 切换频段、Automatic 双行采样、四面体网格自适应及宽带求解过慢的排查。
---

# CST 频域 F 求解器设置

遵守[完整阅读规则](../README.md#完整阅读规则)。先核对求解方法、网格、频率单位和目标频点。仅咨询时给出分段表和设置建议。工程改动走[所属会话](../cst-sessions/SKILL.md)，运行按[EM 仿真](../cst-simulation/SKILL.md)核对授权。

## 跨多个倍频程时先规划分段

遇到 0–260 GHz 这类大跨度请求，优先评估**同一工程、每段独立求解**。整段按高频端细化的网格会增加低频计算开销。分段后各段可独立选网格和采样点，也会增加重复建网和自适应的时间。先查已有效覆盖的频段、实际采样数、网格规模与耗时，再决定拆几段。

- 只需若干工作带时，逐带列出所需范围，包含必要的低频点、谐波和混频产物。留空的频段保留为缺口，避免用跨空档的宽带插值补齐。
- 要求连续覆盖时，相邻段留出可比较的重叠区。分界尽量避开窄谐振、端口截止和模式切换。按[电尺寸和计算成本](../cst-mesh-frequency/references/electrical-size.md)调整分界。
- 例如工程单位为 GHz，可先评估 `(fmin, fmax)` 取 **(0, 20)、(18, 80)、(75, 260)**，分别在 18–20 和 75–80 GHz 复核。分界仅作示例。若下限为零，另列最低必算正频点，核查实际采样。Automatic 会将零下限替换为正频率，DC 需求单独核实。

## 每段的 Frequency samples

对 **General purpose 宽带扫频 + 四面体网格**，需要每段自动选一个网格自适应频点时，开启 **Adaptive tetrahedral mesh refinement**，在 Frequency Domain Solver Parameters 中按下表设置。表中只列两条采样定义，顶部 Max.Range 显示当前模型频带。

| Active | Type | Adapt. | Samples | From | To | 用途 |
|---|---|---|---|---|---|---|
| 勾选 | Automatic | 勾选 | 1 | 留空 | 留空 | 自动选一个网格自适应频点 |
| 勾选 | Automatic | 取消勾选 | 留空 | 留空 | 留空 | 在本段继续自动选点，按 S 参数扫频收敛条件停止 |

两行的 From、To 都留空，随全局频带变化。第一行的 1 限定该行采样数。网格细化轮数由 pass 和 Delta-S 控制。第二行保持启用，核对扫频停止条件与误差目标。对于已知强谐振或单点代表性差的频段，可将第一行换为少量段内 Single 自适应点，保留第二行。详见[自适应选点](../cst-mesh-frequency/references/electrical-size.md#频域-automatic-与-single-自适应)。

## 用 fmin 和 fmax 切换

1. 在同一工程定义有单位说明的 `fmin`、`fmax`，调用 `app.set_frequency_range("fmin", "fmax")`。已有工程沿用原参数名和公式。检查几何、端口与参考面是否也引用这两个量，确保切段时器件保持一致。
2. 切换时成对更新上下限，核对 Max.Range、两行空端点、固定采样点、自适应点和监视器。已有固定行按段审阅，避免旧频段继续参与。先保全已有结果。
3. 原生表已随全局范围联动时，仅切换参数。批量计算按[参数研究](../cst-parameter-study/SKILL.md)配置，每段一个独立序列，各含一对单值，如 `{"fmin":[18],"fmax":[80]}`。三段共三个工况。把两个三值列表放进同一序列会产生九种组合。
4. 脚本配置先查[模型频带与采样行](../cst-mesh-frequency/references/frequency-and-adaptation.md#模型频带与采样行)。从 0.4.14 起，所属会话检查 worker 具备 `fd-inherit-model-band-v1`。保留现有匹配表。确认整表替换且已开启四面体自适应时，一次写入下列配置。

```python
app.set_frequency_range("fmin", "fmax")
app.configure_fd_frequency({
    "replace_intervals": True,
    "sampling_intervals": [
        {"start": None, "stop": None, "spacing": "automatic", "samples": 1, "adaptation": True},
        {"start": None, "stop": None, "spacing": "automatic", "samples": None, "adaptation": False},
    ],
})
```

`start`、`stop` 分别对应 From、To。显式填 `None`、JSON 的 `null` 或空字符串均可留空。两端都留空时，后续只改 `fmin` 和 `fmax`。仅留空一端时，另一端保持固定，逐段核对有效上下限顺序。数值 0 是显式端点。Single 行仍用两个相同的正频率。

## 逐段核验

配置阶段核对保存的频带和采样表，缺少读回的字段标为待核实。获准求解后按段记录参数、原生扫参的正 Run ID、实际采样频点、网格规模、Delta-S、扫频收敛和用时。并行或残差问题查[求解器设置](../cst-simulation/references/solver-settings.md)。

合并前统一端口顺序、模式、参考面与归一化阻抗。在重叠区的共同频点比较复数 S 参数，按项目容差检查差异。差异超限时先查网格、采样和端口，再决定补算。保留各段原始数据及接缝来源。

依据为 CST 2026 本机帮助中的 Frequency Domain Solver Parameters、Frequency Domain Solver Overview、FDSolver.AddSampleInterval 和频率采样区间空档警告。
