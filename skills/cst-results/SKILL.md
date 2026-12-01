---
name: cst-results
description: Read and analyze exported files or saved CST results. Use for existing curves, result-tree data, or per-Run-ID Touchstone files from a completed EM parameter sweep.
---

# Read or export existing CST results

Select the source and requested output. For exported CSV, JSON, Touchstone or text logs, read the file in the sandbox. Preserve the recorded axes, units, port order and case identity.

For native data, use the licensed host from the first `cst.results` or `cst_solver.Result` import with `sandbox_permissions="require_escalated"`. Run unattended Windows Python through the [hidden launcher](../keysight-ads-simulation/scripts/invoke_hidden.ps1) for both native and file-only work.

- **Read a saved result.** Select the project, result domain, tree item and explicit Run ID. Report the requested values, units, conversion and source. If the item is missing, report its path and Run ID. A saved project can be read without starting a Design Environment. Use the [owning session](../cst-sessions/SKILL.md) for a live project read.
- **Export a saved EM sweep.** Follow [per-Run-ID Touchstone export](references/exports-and-history.md#exporting-em-sweep-points-as-touchstone-files). Match the manifest to the requested parameter combinations and deliver the files with their port map, reference impedance and frequency unit.
- **Export a complex 3D field.** Submit `export_complex_field_ascii` with `project_id` and the full `tree_path` (for example `2D/3D Results\E-Field\<monitor leaf>`). Optional `step` sets a fixed spacing in project length units. Use the returned file path and its labelled Cartesian coordinates and Re/Im columns. Export each case before changing results.
- **Capture a model picture.** Submit `capture_model_view_png` with `project_id`. It selects the model view and exports the three-dimensional structure. This and the complex-field export use the existing session worker's `model3d-export-v1` capability.
- **Check the current display.** For an already displayed model, schematic, result graph or dialog, take a [read-only window screenshot](../../docs/guides/window-snapshots.md) and inspect the returned PNG. This does not require a worker or Computer Use and preserves the current display selection. Use Computer Use only for necessary navigation or interaction unavailable through the API. Read exact curve values and acceptance metrics from the result data.
- **Analyze a CSV and deliver a report.** Use [the file-analysis recipe](../../docs/guides/python-usage.md#离线数据分析) with the exact metric, GHz frequency axis, dB threshold and requested band. It returns a source hash, bounded summary and JSON/CSV/HTML paths. Check those artifacts against the requested units and criterion; malformed input must be corrected from the source, never replaced with sample data.
- **Measure bands or resonances from arrays.** Use `cst_automation.curves` for contiguous bands and sampled resonances; keep full arrays in artifacts and report derived measurements with their source curves.

For a frozen project or a cache-retention check, follow the [noninteractive frozen-package read procedure](../../docs/guides/reusable_operations.md#从冻结副本读曲线). Before a parameter rerun or a history comparison, read [parameter-study history](references/exports-and-history.md#parameter-study-history). For bad-element attribution, use the [warning snapshot and native ID checks](../../docs/guides/reusable_operations.md#告警网格快照与归因).

For an automatic export step in the project, use [CST result templates](../cst-result-templates/SKILL.md). For reader interfaces, consult the matching [result API](../../docs/packages/cst_solver.md) or [Python example](../../docs/guides/python-usage.md).
