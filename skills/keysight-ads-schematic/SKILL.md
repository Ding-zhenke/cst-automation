---
name: keysight-ads-schematic
description: Create, edit, open or review editable Keysight ADS schematics, hierarchical cells and instance parameters. Use for copying static values to an HB schematic for manual tuning.
---

# Keysight ADS schematics

Build and edit headlessly unless desktop interaction is requested. Show multiple cells inside the same Main. Keep one ADS Main per task. Before opening a desktop workspace, follow [Main reuse and switching](../keysight-ads-simulation/references/ads-agent-bridge.md#one-main-per-task). Reuse the full workspace path across slots. When switching, safely close the previous task-owned Main first. If it has pending edits or a running job, keep it and defer the switch.

Identify the workspace, library, cell and view. For an existing design, read its current values and units. When copying static parameters into an HB testbench, read both designs, map the requested parameters, and preserve the target's pump, bias, sources and sweep settings unless explicitly selected for editing.

Before the first ADS import or launch, follow the [native preflight](../keysight-ads-simulation/references/environment-and-compatibility.md#mandatory-preflight) on the licensed host with `sandbox_permissions="require_escalated"`. Use the linked hidden ADS Python launcher for unattended Windows work. Before writing, inspect the destination and apply [workspace safety](../keysight-ads-simulation/references/environment-and-compatibility.md#workspace-safety).

Use the [Design Environment API and parameter checks](../keysight-ads-simulation/references/design-and-simulation.md#build-with-the-design-environment-api). For a parameter inherited from a shared cell or variable, locate its owner and use the target instance override where supported. Edit the identified design in place when requested. Use the workspace creation steps for a new project. Save, read back instance parameters and compare the generated netlist against the intended changes. For manual tuning, that saved editable design completes the task.

Preserve an agreed source and bias topology. For a new single-tone testbench with separate DC injection, prefer `P_1Tone` for RF and pump, set power in dBm, use the built-in `Z` once and explicitly set every power source to `Vdc=0 V`. By default inject bias from a separate `V_DC` through `Ideal_BiasTee`. Use the [cell builder](scripts/ideal_bias_tee.py) and follow [pin order and wiring checks](../keysight-ads-simulation/references/nonlinear-rf-workflows.md#ideal-bias-tee). Keep the bias source and its adjustment on the parent sheet.

For a requested combined SP/HB schematic, check [shared variables and independent testbench wiring](../keysight-ads-simulation/references/nonlinear-rf-workflows.md#joint-sp-and-hb-testbench).

For new schematics and layout reflows, follow [compact placement and visible wiring](../keysight-ads-simulation/references/hierarchical-schematic.md#place-and-verify-each-sheet) on the top and child sheets. Split long VAR blocks by function and check complete symbol and annotation footprints, including HB and Optim. When the user requests an open schematic window, use the [desktop window API](../keysight-ads-simulation/references/design-and-simulation.md#open-an-editable-schematic-in-desktop-ads), verify the returned context and leave the window open. Read the [Agent Bridge guide](../keysight-ads-simulation/references/ads-agent-bridge.md) when using or repairing that bridge.
