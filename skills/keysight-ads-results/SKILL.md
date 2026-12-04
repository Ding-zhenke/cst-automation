---
name: keysight-ads-results
description: Read saved Keysight ADS .ds or exported network data, measure joint isolator bands or phase differences, rank candidates, and create or open .dds Data Displays.
---

# Keysight ADS results and Data Display

Read datasets and create displays headlessly. Open requested DDS windows through the workspace's existing Main. Keep one ADS Main per task. Before opening a desktop workspace, follow [Main reuse and switching](../keysight-ads-simulation/references/ads-agent-bridge.md#one-main-per-task). Reuse the full workspace path across slots. When switching, safely close the previous task-owned Main first. If it has pending edits or a running job, keep it and defer the switch.

Start from the identified dataset or display and its linked dataset. Resolve the block, signal, axes, direction, units and source run needed for the requested quantity. Existing exported CSV or JSON can be analyzed offline.

For added phase of a line, compare its saved complex S21 with a straight reference of the same port span, reference planes and impedance at the specified physical frequency. Report the phase of their complex ratio and the transmission change. For a new physical line or a missing EM extraction, select [ADS layout](../keysight-ads-layout/SKILL.md).

Before the first ADS import or launch, follow the [native preflight](../keysight-ads-simulation/references/environment-and-compatibility.md#mandatory-preflight) on the licensed host with `sandbox_permissions="require_escalated"`. Use the linked hidden ADS Python launcher for unattended Windows work. Before writing, inspect the destination and apply [workspace safety](../keysight-ads-simulation/references/environment-and-compatibility.md#workspace-safety).

- **Read or plot a result.** The parsed `.ds` is the source of truth for numerical acceptance. Never derive numerical values from screenshots when structured data is available. [Validate the dataset](../keysight-ads-simulation/references/dataset-and-dds.md#read-and-validate-ads-datasets) and [export calculations or plots](../keysight-ads-simulation/references/dataset-and-dds.md#export-calculations-and-plots) as requested. Report missing blocks or samples against the identified file.
- **Compare isolator bandwidths.** For saved bidirectional carrier curves, use the [joint-band calculation](#joint-isolator-bandwidth) to merge the confirmation and local fine scans and rank the sampled bands containing the target frequency.
- **Create a display.** [Create the DDS](../keysight-ads-simulation/references/dataset-and-dds.md#create-a-data-display-file), then [reopen and compare](../keysight-ads-simulation/references/dataset-and-dds.md#reopen-and-compare) its dataset and traces. For headless delivery, record `GUI check is not applicable`.
- **Show the native window.** Follow [native Data Display delivery](../keysight-ads-simulation/references/dataset-and-dds.md#deliver-a-native-data-display-window), verify the intended dataset and plots in that window, and leave it open.

## Joint isolator bandwidth

For [joint ADS optimization](../diode-isolator-design-workflow/SKILL.md#joint-ads-optimization), the carrier helper below evaluates only the pumped criteria. Match the pump-off SP samples separately and intersect both pointwise verdicts before ranking or reporting a combined band. Missing static samples leave the combined verdict unverified.

Identify the candidate, port order and pass direction. Check that forward and reverse carrier exports and all refinements use the same circuit, pump, bias, RF input, reference impedance and wave normalization. For HB carrier results use the finite-drive carrier wave ratios evaluated with each direction separately excited. Retain the dataset and netlist identities alongside the input CSVs.

Give one CSV per linear sweep with columns `RF_GHz,S11dB,S22dB,S21dB,S12dB`. The frequency is in GHz and each response is signed magnitude in dB. For pass direction `S12` (port 2 to port 1), isolation is `S12dB - S21dB` and insertion loss is `-S12dB`. Direction `S21` exchanges the transmission terms. The helper derives both quantities from the two transmission columns.

For each candidate give the base sweep first, followed by any local refinements inside its frequency range. Supply each sweep's expected start, stop and step from its run settings. The helper checks every grid including both endpoints, requires each refinement to share a measured sample with an earlier grid, compares coincident S terms and signed isolation (default tolerance 0.01 dB), and requires identical per-metric verdicts. It keeps the finest measurement at a shared frequency. Frequency matching uses 1e−9 GHz absolute tolerance.

Example using two carrier CSVs. With the Python package or at the repository root use the module entry point. In the installed plugin invoke the [bundled script](scripts/isolator_bands.py) with the same arguments. On Windows use the [hidden launcher](../keysight-ads-simulation/scripts/invoke_hidden.ps1) for unattended execution.

```text
python -m cst_automation.isolator_bands --sweep A 9 11 0.25 coarse.csv --sweep A 9.75 10.25 0.0625 fine.csv --direction S12 --anchor-ghz 10 --min-iso-db 20 --max-s11-db -15 --max-s22-db -15 --strict s11 s22
```

This example uses ISO ≥ 20 dB and both reflections < −15 dB. Add `--max-il-db 8` for pointwise IL ≤ 8 dB. Each limit is inclusive unless its name (`iso`, `s11`, `s22`, `il`) appears after `--strict`. Repeat `--sweep` with a new candidate name to compare designs under the same criteria. Library callers can pass `Sweep.from_csv(path, start_ghz, stop_ghz, step_ghz)` objects to `analyze_isolator_band(sweeps, criteria)` or `rank_candidates({name: sweeps}, criteria)`. Import these functions and `BandCriteria` from `cst_automation.isolator_bands`.

The JSON includes the measured anchor, grid sizes, overlap counts and maximum overlap discrepancy. A failed anchor gives `band: null` and its failed metrics. A passing anchor selects its contiguous segment. Bandwidth is the last passing sample frequency minus the first. Each immediate neighbor includes its values and all failed metrics, or is null at a sweep endpoint. Mean IL uses trapezoidal integration of IL in dB over frequency, divided by sampled bandwidth. A single-point band uses that sample's IL. The report includes maximum IL, minimum isolation and worst reflections.

Select the objective with `--rank-by` or the Python keyword `rank_by`. The default `bandwidth` maximizes width and breaks ties by lower mean IL. Use `mean-il` or `max-il` to minimize the respective loss over each candidate's joint band, breaking ties by greater bandwidth. Failed anchors rank last in every mode. Each ranked JSON entry records its objective. Ranking requires matching base start, stop and step within 1e−9 GHz and equal base sample counts. Each candidate can refine its own suspected internal dips on a different local grid.
