---
name: keysight-ads-simulation
description: Configure or run Keysight ADS circuit analyses and optimization, including DC, SP and native HB sweeps. Select for controller setup, solver execution or diagnosing a circuit run.
---

# Keysight ADS circuit simulation

Run simulations and sweeps headlessly. Never launch a Main per candidate, frequency, retry or result. Keep one ADS Main per task. Before opening a desktop workspace, follow [Main reuse and switching](references/ads-agent-bridge.md#one-main-per-task). Reuse the full workspace path across slots. When switching, safely close the previous task-owned Main first. If it has pending edits or a running job, keep it and defer the switch.

Identify the testbench, requested analysis, excitation, sweep axes and intended deliverable. For setup only, save and verify the controller, sources and emitted netlist, then finish. For an authorized run, deliver the exact netlist, log, current dataset and requested measurements.

For multiple compute hosts, choose [one-command UU dispatch, ADS launch and return](references/uu-batch.md) or [shared-directory dispatch and collection](references/batch.md). Keep native frequency sweeps intact. Send only reviewed independent netlists and their declared dependencies to approved resources. Run the pinned batch on each licensed host and collect its datasets and logs.

For CST EM sweep exports, run the [offline handoff check](../../docs/guides/cosimulation_handoff.md)
with `review_handoff("ads", source, target, manifest_path=...)` before relying on the network.
Resolve the actual file in the emitted netlist against the simulator working directory.
Reuse the verified Run ID and network across circuit-only changes while checking each new frequency requirement.

When comparing geometry with a fixed pump, reuse the requested drive conditions. When asked to optimize the pump at each pitch, group trials and select a drive independently for each geometry. Keep the requested harmonic order, input power and target band with each result.

Before the first ADS import or launch, follow the [native preflight](references/environment-and-compatibility.md#mandatory-preflight) on the licensed host with `sandbox_permissions="require_escalated"`. Use the linked hidden ADS Python launcher for unattended Windows work. Before writing, inspect the destination and apply [workspace safety](references/environment-and-compatibility.md#workspace-safety).

- **Configure joint SP/HB only when requested.** Apply the selected [testbench and controller bindings](references/nonlinear-rf-workflows.md#joint-sp-and-hb-testbench). For a single analysis retain just its requested goals.
- **Configure a testbench.** Use the official Python API and [select the analysis from the measurement](references/design-and-simulation.md#select-the-analysis-from-the-measurement). For amplifier, filter or RF switch studies, read the common contract and matching section of [linear RF workflows](references/linear-rf-workflows.md). For mixer or oscillator analyses, use the corresponding sections of [nonlinear RF workflows](references/nonlinear-rf-workflows.md).
- **Set HB power and bias.** Preserve the requested source model. For a new single-tone bench with separate DC injection, prefer `P_1Tone` for RF and pump. In this configuration set every power source to `Vdc=0 V`, expose power in dBm and set the output impedance once in `Z`. By default inject bias from an independent `V_DC` through [Ideal_BiasTee](references/nonlinear-rf-workflows.md#ideal-bias-tee) at the biased port. Keep the DC path when disabling a tone. Check [generator levels](references/nonlinear-rf-workflows.md#hb-signal-generators) and both paths in the emitted netlist.
- **Sweep HB frequency.** Read [native HB RF-frequency sweeps](references/nonlinear-rf-workflows.md#native-hb-rf-frequency-sweeps). Sweep the requested RF axis inside ADS for each fixed pump, bias, state and excitation direction. Report simulator invocations and frequency points separately.
- **Run and verify.** Follow [run and preserve solver evidence](references/design-and-simulation.md#run-and-preserve-solver-evidence). Resolve relative model and SNP paths from the actual working directory. Write new outputs to a dedicated directory. Check simulator status and log, then [validate the requested dependent signals and all sweep axes](references/dataset-and-dds.md#read-and-validate-ads-datasets). The default `flow` reports measured values and uses any requested limits for screening and ranking. For explicit `release`, apply the requested limits, coverage and [reproducibility checks](references/design-and-simulation.md#release-reopen-and-reproducibility).
- **Conditional inputs and failures.** For a CST network, verify the exact run, port map and input file using [CST to ADS handoff](references/cst-ads-bridge.md). For a failed run, read the matching [troubleshooting section](references/troubleshooting.md). For release-specific identifiers use the [installed documentation index](references/official-doc-index.md).

For requests using this skill's former broad name, select the requested deliverable directly: [editable schematic or parameter change](../keysight-ads-schematic/SKILL.md), [saved dataset or display](../keysight-ads-results/SKILL.md), or [layout, EM or fabrication](../keysight-ads-layout/SKILL.md).
