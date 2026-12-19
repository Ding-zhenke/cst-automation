# Nonlinear RF workflows

Use this reference for a mixer or oscillator, and for nonlinear amplifier or switch measurements such as compression, harmonics, intermodulation, or load pull. The rules below are grounded in the local ADS 2026 Update 1 installation at `D:\Program Files\Keysight\ADS2026_Update1`; route uncertain controller or component properties through [official-doc-index.md](official-doc-index.md).

## Common contract

Keep build, solver, and performance verdicts independent. The default `flow` proves a correctly represented nonlinear problem, successful solver/log classification, and finite expected dataset content. Use requested limits for screening and ranking in any flow. Explicit `release` adds formal performance acceptance with the requested coverage and robustness evidence.

Record tone order, powers, impedances, bias, harmonic and mixing orders, oversampling, oscillator-search settings, requested spectral products, phasor convention, and frequency/amplitude tolerances before simulation. Select the intended HB block and signal by identity; a dataset's existence or a converged but physically wrong setup is not acceptance.

## Joint SP and HB testbench

For a combined pump-off SP and bidirectional HB optimization, one possible layout uses three isolated instances of one device cell. Share the geometry, reference planes, model and operating bias. Keep the source and signal nets independent. Turn off only the pump tone for SP. Excite one RF port at a time for HB with the opposite port matched. Use a matching network for each geometry.

Bind each `Goal.SimInstanceName` to its actual analysis controller and check its physical RF axis and units. Verify the active Optim includes exactly the selected goals and tunable variables. Compare the emitted netlist with the requested goals. Only intersect states when the objective requires it, on matching measured points. Use the actual source model and preserve each analysis's bias and termination settings.

## HB signal generators

Preserve the specified source topology when reproducing a design. The following example uses independent DC injection.

For single-tone RF and pump generators, prefer `ads_sources:P_1Tone`. Give
each port a unique `Num`. Set `Z` to the generator output impedance (typically
`50 Ohm`) and use separate dBm variables for the two levels. Convert to watts
inside `P` with `dbmtow`. Set every power source's `Vdc` explicitly to
`0 V`, including inactive ports. Use the [independent bias path](#ideal-bias-tee)
for any required DC injection.

| Parameter | RF | Pump |
| --- | --- | --- |
| `P` | `polar(dbmtow(P_RF_dBm),0)` | `polar(dbmtow(Pump_dBm),0)` |
| `Freq` | `RF_GHz GHz` | `Pump_GHz GHz` |
| `Z` | `50 Ohm` | `50 Ohm` |
| `Vdc` | `0 V` | `0 V` |

Use the requested phases in degrees. With unity modulation, `P` is the
available power into a conjugate match at the generator plane. Account for
feed losses and mismatch when comparing with power absorbed by the device.

When converting a voltage drive with real series resistance `R`, use its
open-circuit sinusoidal peak `Vpk`. Then `P_W = Vpk²/(8R)` and
`P_dBm = 10 log10(P_W/0.001)`. For example, 4 V peak with 50 Ω gives
40 mW (16.0206 dBm) and 2 V peak across a matched load. Move the generator
resistance into `Z` once. Keep physical line and circuit resistances.

Check saved parameters and the emitted netlist in both directions. Verify
port numbering, power, frequency, phase, impedance and DC paths. Keep the
inactive port terminated. For a disabled tone use zero watts while
preserving the requested bias. A 0 dBm tone supplies 1 mW into a match.

## Ideal bias tee

For a separate bias path, use a dedicated `ads_sources:V_DC` and the three-pin
`Ideal_BiasTee` at each port requiring combined RF and DC. Set the bias on
the DC source alone, e.g. `bias.parameters["Vdc"].value = "PumpBias"`.
Keep RF, pump, bias and termination settings on the parent sheet.

| Pin | Parent connection | Inside the editable cell |
| --- | --- | --- |
| 1 · RF | Generator positive, `Vdc=0 V` | `ads_rflib:DC_Block`, Mode=1, passes nonzero frequencies to pin 3 |
| 2 · DC | Positive of independent `V_DC` | `ads_rflib:DC_Feed`, Mode=-1, passes DC to pin 3 |
| 3 · RF_DC | Biased device port, e.g. P3 | Common junction |

Ground the source returns for a single-ended drive. The generator's 50 Ω
stays on the RF side of the block. Keep the specified far-end termination
and any actual DC block at P4. Use separate instances and nets per testbench.
When migrating an existing drive, clear the old generator offset and move its
signed bias expression to the independent supply. Preserve unrelated sources,
physical resistors and current probes. Retain a legacy drive for an explicit
reproduction or when editing only unrelated parameters.

Use [ideal_bias_tee.py](../../keysight-ads-schematic/scripts/ideal_bias_tee.py)
from the selected plugin or repository. Load the helper in the ADS Python
process that owns the open target library. With its scripts directory on
the import path, create or validate the cell before placing an instance.

```python
from ideal_bias_tee import ensure_bias_tee

master = ensure_bias_tee(library)
tee = top.add_instance(master, (x, y), name="Tee1")
rf, dc, combined = [tee.inst_term_numbered(n).inst_pins[0].snap_point for n in (1, 2, 3)]
```

Wire the three snap points to the corresponding parent pins. Reuse a verified
cell. Resolve a conflicting cell definition before making changes. For a new
standalone example, run the following from the repository or plugin root
after preflight with a fresh destination. The helper saves and reopens the
cell, symbol and 50 Ω example without launching a solver.

```powershell
& ./skills/keysight-ads-simulation/scripts/invoke_ads_python.ps1 -AdsRoot $adsRoot -Script ./skills/keysight-ads-schematic/scripts/ideal_bias_tee.py -ScriptArgs @($newWorkspacePath)
```

Check the generated subcircuit and the parent connection order. ADS 2026
emits both ideal elements as `Short` with distinct modes.

```text
define Ideal_BiasTee ( RF DC RF_DC )
Short:Block1 RF RF_DC Mode=1
Short:Feed1 DC RF_DC Mode=-1
end Ideal_BiasTee
Ideal_BiasTee:Tee1 Pump_RF Bias_DC OUT
Port:Pump Pump_RF 0 Num=1 Z=50 Ohm P[1]=polar(dbmtow(Pump_dBm),0) Freq[1]=PumpFreq Vdc=0 V
V_Source:Bias Bias_DC 0 Type="V_DC" Vdc=PumpBias
```

After an authorized run, check the zero-frequency HB component (all mix
indices zero) at the generator side, supply and combined node. In the ideal
50 Ω example a 1 V supply gives 1 V DC at OUT, 20 mA through the load and
0 V DC at Pump_RF. For a device, read back the actual port and junction
voltages. Record the source setting separately.

## Native HB RF-frequency sweeps

For an HB RF-frequency scan, use the native controller `SweepVar` and `SweepPlan`
(or its DE Start/Stop/Step settings) before considering an external RF-point loop.
Keep pump frequency, pump amplitude, bias and other state parameters fixed within
each sweep. Run the whole RF axis in one `CircuitSimulator.run_netlist` call per
state and excitation direction; native HB continuation can reuse the previous
point's solution. Set `Restart=no` when that continuation is intended.

Plan and report simulator invocations separately from frequency points. For
example, seven pump settings and two directions require 14 directional sweeps;
61 RF points per sweep produce 854 directional frequency points, not 854 process
launches. Validate one complete native sweep's current `.ds` axis and finite
results before submitting the remaining sweeps.

Generate the controller through the installed DE API and inspect the emitted
netlist. A two-tone finite-power example, with `RF_GHz` a dimensionless variable
used as `RF_GHz GHz` by the RF sources, is:

```text
RF_GHz=110
SweepPlan:RFPlan Start=110 Stop=170 Step=1
HB:HB1 Freq[1]=PUMP_GHz GHz Order[1]=16 Freq[2]=RF_GHz GHz Order[2]=1 MaxOrder=17 Oversample[1]=4 Oversample[2]=4 Restart=no SweepVar="RF_GHz" SweepPlan="RFPlan"
```

The 16/1 orders and 4/4 oversampling are an example, not universal accuracy
settings. Select and validate truncation for the requested device and metric.
Keep sweep values and source frequency units consistent. ADS requires a quoted
string for `SweepVar`; in the DE API assign
`hb.parameters["SweepVar"].value = '"RF_GHz"'`, then verify the saved netlist.

Preserve the requested RF power and full nonlinear HB analysis. A 0 dBm request
must remain 0 dBm; do not switch to pumped small-signal analysis just to accelerate
the sweep. Retain LO/pump and RF as separate HB fundamentals where appropriate.
A coincident-frequency warning alone is not a reason to replace the whole scan
with hundreds of common-fundamental harmonics. Select mix indices and physical
frequencies from the native dataset; coherently sum terms at the same physical
frequency for a total finite-power carrier metric, and retain the warning.

Use pointwise process launches only for an explicit user request, an isolated
failure/accuracy diagnostic, or a demonstrated native-sweep limitation. Record
the reason and affected points; preserve successful native sweeps and failed
attempts rather than restarting the complete RF grid. Native frequency sweeping
does not by itself validate harmonic accuracy or device performance. Report
measured solver-call wall time and native stopwatch time separately; an earlier
8-second sweep is not a runtime requirement for another network.

## Mixer

### Build contract

For an ordinary two-tone large-signal mixer smoke test, configure LO and RF as the two harmonic-balance fundamentals. Put the LO, normally the largest and most nonlinear tone, in `Freq[1]`, and put RF in `Freq[2]`. **IF is an output**, not a third fundamental. Declare a separate IF or `SS_Freq` only for the documented small-signal mixer analysis that requires it.

- Ground the negative terminals of both one-tone sources and provide all required DC return paths.
- Name the output node, define source/load impedances, and verify the saved `instance.parameters` and emitted netlist.
- Use `MaxOrder >= 2` so sum/difference products are represented. Select LO/RF harmonic orders from the requested model, bandwidth, accuracy, and convergence needs; record the chosen values and compare order or oversampling settings when truncation affects the requested metric. Do not impose a fixed pair of harmonic orders as a universal default.
- With LO as fundamental 1 and RF as fundamental 2, RF-minus-LO is identified by `Mix[1] = -1` and `Mix[2] = 1`. If tone order reverses, derive the indices from the actual frequencies. Match both mix indices and frequency within a numerical tolerance.

### Default flow

Run one isolated HB case, classify the log, open the intended HB block, and require a finite nonzero IF complex value plus at least one expected source tone or other nonlinear combination. For the ordinary difference product, compute `f_IF = |f_RF - f_LO|` (equivalently, `IF = |RF - LO|`) from the requested tones and match it within an explicit numerical tolerance. As a non-normative arithmetic example only, tones at 1.0 GHz and 1.1 GHz differ by 100 MHz; those values are not a default test specification. This demonstrates the mixer flow but does not establish conversion gain, isolation, compression, match, noise, or hardware performance.

When `V` is a peak complex voltage across real load `R`, compute available power as `P = |V|^2 / (2R)` and then dBm. State the convention; do not silently treat a peak phasor as RMS.

### Release additions

- Apply explicit conversion-gain/loss, LO-RF-IF isolation, input/output match, compression, intermodulation, spur, and noise limits only where the model and analyses support them.
- Run every required RF-frequency, LO-power, input-power, bias, temperature, model, and impedance sweep. Compare truncation/order or oversampling settings when precision is material.
- Reopen and rerun into a separate output root, compare netlist hashes, product rows, metrics, and warning classes, and retain both runs.
- Label behavioral-model results as model-bounded and ideal ring isolation as an ideal symmetry upper bound rather than a hardware guarantee.

## Oscillator

### Build contract

Use ADS harmonic-balance oscillator analysis to solve the unknown oscillation frequency and steady-state spectrum. In ADS 2026 U1, the preferred node-identification method is **OscProbe**; it identifies a suitable node, or two nodes for a differential oscillator, in the active-device feedback path or resonant tank. Do not choose a DC-only bias node or output-buffer node.

An **OscPort** or differential `OscPort2` is the supported alternative when its insertion into the feedback loop is appropriate. Configure oscillator mode consistently with the chosen method. `Freq[1]` normally represents the unknown oscillator fundamental with fundamental index 1; provide a realistic initial frequency/search range and adequate harmonic order.

Verify device bias, feedback/tank connectivity, the selected oscillator node or OscPort location, output/load isolation from the resonator when appropriate, controller parameters, and emitted netlist before solving.

### Default flow

1. Run one isolated oscillator HB analysis and require solver completion without fatal or license errors.
2. Select the oscillator result block and verify a finite solved fundamental frequency, finite nonzero fundamental output, and the expected harmonic-axis structure.
3. Report frequency and spectrum from the parsed `.ds`. This proves the oscillator flow only; it does not prove startup margin, output-power specification, tuning range, pulling, phase noise, or hardware operation.

### Release additions

- Apply explicit oscillation-frequency/tuning-range, output-power, harmonic, current, efficiency, mode-selection, startup or loop-margin, load-pull/pushing, and corner limits supported by the model.
- Enable and validate **phase noise** only as an explicit release requirement. Record offset-frequency sweep, selected output node, carrier/harmonic settings, noise contributors, and units such as dBc/Hz; inspect the exact phase-noise variable and axis in the current dataset.
- Use adequate sideband/noise mixing settings and compare numerical settings when small-offset phase noise is sensitive to truncation or matrix stability.
- Reopen and rerun in a new directory, comparing solved frequency, requested spectral or phase-noise points, logs, and netlist hashes.

Local routes include `HB_Configuration_-_Oscillator.html`, `Harmonic_Balance_Simulation_for_Oscillator_Analyses.html`, `Oscillator_Phase_Noise_Analysis.html`, and `%HPEESOF_DIR%\examples\RF_Microwave\LearnOsc_wrk.7zads`.

## Convergence and evidence

Before changing tolerances, confirm topology, bias/DC paths, tone definitions, oscillator nodes, harmonic/mixing order, and oversampling. Use detailed solver status to separate nonconvergence from precision/truncation warnings. Too few harmonics can converge inaccurately; too many can create an ill-conditioned problem.

Retain the netlist, combined simulator log, dataset block/axis inventory, selected rows, formulas, CSV/JSON, and run paths. Mark an unexecuted release metric `not verified`; do not turn solver success into a performance pass.
