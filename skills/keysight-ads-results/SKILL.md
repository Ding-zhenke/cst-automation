---
name: keysight-ads-results
description: Use when reading Keysight ADS datasets, exporting RF responses, measuring phase differences or working with .dds Data Displays.
---

# Keysight ADS results and Data Display

Read datasets and create displays headlessly. Open requested DDS windows through the workspace's existing Main. Keep one ADS Main per task. Before opening a desktop workspace, follow [Main reuse and switching](../keysight-ads-simulation/references/ads-agent-bridge.md#one-main-per-task). Reuse the full workspace path across slots. When switching, safely close the previous task-owned Main first. If it has pending edits or a running job, keep it and defer the switch.

Start from the identified dataset or display and its linked dataset. Resolve the block, signal, axes, direction, units and source run needed for the requested quantity. Existing exported CSV or JSON can be analyzed offline.

For added phase of a line, compare its saved complex S21 with a straight reference of the same port span, reference planes and impedance at the specified physical frequency. Report the phase of their complex ratio and the transmission change. For a new physical line or a missing EM extraction, select [ADS layout](../keysight-ads-layout/SKILL.md).

Before the first ADS import or launch, follow the [native preflight](../keysight-ads-simulation/references/environment-and-compatibility.md#mandatory-preflight) on the licensed host with `sandbox_permissions="require_escalated"`. Use the linked hidden ADS Python launcher for unattended Windows work. Before writing, inspect the destination and apply [workspace safety](../keysight-ads-simulation/references/environment-and-compatibility.md#workspace-safety).

- **Read or plot a result.** The parsed `.ds` is the source of truth for numerical acceptance. Never derive numerical values from screenshots when structured data is available. [Validate the dataset](../keysight-ads-simulation/references/dataset-and-dds.md#read-and-validate-ads-datasets) and [export calculations or plots](../keysight-ads-simulation/references/dataset-and-dds.md#export-calculations-and-plots) as requested. Report missing blocks or samples against the identified file.
- **Export bidirectional responses.** Preserve the direction, finite-drive wave convention, source settings and RF axis. Match source conditions and frequency samples when comparing datasets.
- **Create a display.** [Create the DDS](../keysight-ads-simulation/references/dataset-and-dds.md#create-a-data-display-file), then [reopen and compare](../keysight-ads-simulation/references/dataset-and-dds.md#reopen-and-compare) its dataset and traces. For headless delivery, record `GUI check is not applicable`.
- **Show the native window.** Follow [native Data Display delivery](../keysight-ads-simulation/references/dataset-and-dds.md#deliver-a-native-data-display-window), verify the intended dataset and plots in that window, and leave it open.
