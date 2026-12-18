---
name: diode-isolator-design-workflow
description: Coordinate diode isolator iterations across CST EM, same-project zero-bias circuit S-parameters and pumped ADS HB. Use for joint ADS optimization of pump-off SP and bidirectional HB, stage handoffs, candidate reuse and resumption.
---

# Diode isolator design workflow

Identify the current candidate and the last completed stage in its [owning session](../cst-sessions/SKILL.md). Use that project's geometry, materials, diode model, port map, operating conditions and targets. Follow the [complete reading rule](../README.md#完整阅读规则) for the authorized stage.

## Single-diode microstrip and static Touchstone export

For a single loaded diode and its static S2P deliverable, use [single-diode static SP](../cst-single-diode-static-sp/SKILL.md).

## Isolator workflow with pumped HB

ADS HB 默认将 RF 和泵浦功率源的 `Vdc` 均设为 `0 V`。独立 `V_DC` 经 [Ideal_BiasTee](../keysight-ads-simulation/references/nonlinear-rf-workflows.md#ideal-bias-tee) 向指定控制端加偏置。按实际接线保留另一端的直流回路或隔直器。双向测试分别接线，可共用偏置变量。关泵对照保留同一偏置网络。

For “keep the previous design except …” or a whole-device versus hybrid comparison, [compare the two saved candidates](../cst-sessions/references/candidate-comparison.md) before interpreting a shift. Use their actual pitch, retained branches, EM block pins and source settings. The same comparison records supply the connectivity preview.

| Stage | Evidence to carry forward |
|---|---|
| Current candidate | Record its identifier, exact parameters and topology in the original project. For unchanged topology, retain the CST project, path and window across candidates. |
| CST EM | Bind the native run and its [complex S-matrix](../cst-results/SKILL.md) to that candidate. Check the port map, frequency coverage and applicable EM acceptance criteria before handing off the matrix. |
| Zero-bias CST circuit SP | Run the [same-project Design Studio SP](../cst-circuit/SKILL.md) with the diodes connected, zero external DC and pump, and measurement excitation enabled. Carry forward the native task, run identity and loaded complex S-parameters. |
| Pumped ADS HB | Use the matching EM network and the specified RF, bias and pump in [ADS HB](../keysight-ads-simulation/SKILL.md). Keep the dataset and solver log with the actual source settings, directions and frequency grid. |
| Joint analysis and next candidate | Compare the matching circuit SP and HB data against the project criteria. Record the observed limitation, which candidate inputs will change, and the next affected stage. |

Archive per-candidate inputs, matrices, raw outputs, logs and plots outside the shared project. Verify the saved native run–parameter association and result retention before reusing an earlier case. Bind results to the exact
geometry, materials, ports, model, source conditions and EM input. A changed ADS
bias or pump alone does not invalidate matching EM or zero-bias SP. Keep zero-bias
SP and HB source settings distinct. Never claim a configured task was executed.

## Joint ADS optimization

优化二极管隔离器时，默认在同一张 ADS 顶层原理图联合优化关泵小信号 SP 和带泵双向 HB。只做静态、只调泵浦、手动复制参数或复现旧方案时，按用户指定范围执行。沿用指定的目标频段、通行方向、RF 功率、偏置、泵浦及阶数。分别记录完整扫频范围和目标窗口。

1. 在顶层定义唯一一组可调尺寸。放置同一器件子电路的三个实例，分别用于 SP、RF1 入射 HB、RF2 入射 HB。三个实例共用几何、二极管模型、EM 数据、参考面、参考阻抗和直流偏置，信号节点和源各自独立。尺寸影响固定 SNP 内部几何时，换用该候选对应的 EM 数据。
2. 静态实例只关交流泵浦，保留偏置网络和控制端源、负载阻抗。将 SP 测量端口映射到 RF1、RF2。两路 HB 用相同非零泵浦，分别单端激励、另一端匹配。用各自原 RF 载波的出射波与入射波之比计算传输和反射。若指定关泵有限功率指标，另用相同 RF 功率做关泵 HB。
3. 用一个 `Optim` 调整共享变量。静态和动态 `Goal.SimInstanceName` 分别指向实际分析控制器（如 `SP1`、`HB1`）。核对 SP 的 `freq` 与 HB 原生扫频变量（如 `RF_GHz`）的单位和窗口。各目标使用同一组物理 RF 频点。静态预优化可提供初值，联合阶段每个候选均保留两组目标。

下表以 RF2 → RF1 通行为例。RF1 → RF2 通行时交换两态的 S12、S21。用户指定的限值优先。

| 工况 | 目标窗口内的逐点要求 |
|---|---|
| 关泵 SP | 静态 IL = −dB(S(1,2)) < 4 dB，dB(S(1,1))、dB(S(2,2)) 各 < −10 dB |
| 带泵 HB | ISO = S12dB − S21dB ≥ 20 dB，IL = −S12dB ≤ 10 dB。保留项目要求的带泵两端反射限值。 |

ADS 限值线如采用闭区间，可给静态目标留少量裕量并记录数值。验收用未舍入数据，静态 IL 恰为 4 dB 或任一静态反射恰为 −10 dB 均判失格。优化器加权误差仅用于搜索。

仅配置时，保存并读回网表，核对共享尺寸、独立节点、端口编号、源、目标绑定和频率轴。获准运行后，先用一组参数核对各目标的实际数据来源，再开始迭代。

按同一候选、同一 RF 频点对齐两态数据，分别报告动态达标区间和全部目标共同达标的连续区间。遇到失格、缺测或未收敛点就分段。固定目标窗口要求全窗通过，拓宽带宽时优先比较包含指定中心的区间。两态同步加密带边和隔离低谷，列出带内最差值、对应频率及限制带宽的指标。三组图中标注静态 4 dB 插损线、−10 dB 反射线和共同达标区间，按实际限值调整。

## 每组最终几何的三组结果图

交付隔离器仿真或优化结果时，按以下顺序生成并展示每组最终几何的三组图。用户点名只看局部结果时，按所选范围交付。

1. **静态 SP**。使用指定直流偏置、关闭泵浦的小信号 SP。传输面板叠画 S21/S12，反射面板叠画 S11/S22。注明实际偏置及重合曲线。流程中的零偏 SP 仅在指定偏置为零时用作这组对照。
2. **带泵 HB 载波**。在同一偏置和泵浦条件下分别激励两个 RF 端口，提取原 RF 载波。传输面板叠画 S21/S12，反射面板叠画 S11/S22。若叠加静态对照，同一 S 参数用同色，HB 用实线，静态用虚线。
3. **隔离度与插损**。同图画带泵 ISO、带泵 IL、同几何同偏置的静态 IL。先按当前项目确定通行方向，以 dB 传输量计算 IL = −T通、ISO = T通 − T阻，保留 ISO 符号；静态 IL 取同一通行方向。默认标出 20 dB 隔离线、10 dB 插损线及实际优化频段，项目另定指标时采用其限值。

三组图用 RF 输入频率（GHz）和幅值（dB），展示完整已有扫频。对照数据核对几何、端口、参考面和 RF 采样点。图注注明偏置、泵浦频率与波形、RF 激励功率和通行方向。收尾逐组打开导出图，核对面板和曲线，按 1–3 列出对应文件。缺数据时先交付已有曲线，并列明缺少的方向、频点或工况。

## Which handoff to use

- For static SP preparation, reviewed recovery or measurement ports, read [static SP routes](references/engineering-handoffs.md#static-sp-routes) and the [integration contract](../../docs/guides/diode_workflow_integration.md). Verify the actual terminations and EM identity. Keep exploratory and formal acceptance separate.
- For a requested diode performance evaluation, deliver actual VAK(t) with the matching metrics and source data under [device characterization](../cst-device-characterization/SKILL.md).
- When resuming a scan, inspect the original session and job first. Reuse a point only after checking the actual case, solver status and saved data. Leave active or unresolved submissions with their original job. For a scan driver, use the [resumption and journal checks](references/engineering-handoffs.md#scan-resumption-and-project-journals).
- To implement a new noninteractive Windows launcher, read the [background process settings](references/engineering-handoffs.md#windows-background-processes). For engineering work, use the standard [hidden launcher](../README.md#执行环境).

Report raw complex data, units and input identities alongside the relevant mesh, residual, frequency sampling, DC-fit and HB-truncation evidence. Preserve failures and the project's resource limits and acceptance thresholds.

## Shared SNP input for ADS circuits and scans

When several ADS circuits share one EM network, follow the [shared SNP source, netlist and archive checks](references/engineering-handoffs.md#shared-snp-input-for-ads-circuits-and-scans).
