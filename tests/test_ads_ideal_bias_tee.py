"""Offline tests against the form emitted by ADS 2026 for the bias tee example."""

import importlib.util
from pathlib import Path

import pytest


SKILLS = Path(__file__).resolve().parents[1] / "skills"
SCRIPT = SKILLS / "keysight-ads-schematic/scripts/ideal_bias_tee.py"
spec = importlib.util.spec_from_file_location("ideal_bias_tee", SCRIPT)
tee = importlib.util.module_from_spec(spec)
spec.loader.exec_module(tee)

EXAMPLE = """
define Ideal_BiasTee ( RF  DC  RF_DC )
Short:Block1 RF RF_DC Mode=1
Short:Feed1 DC RF_DC Mode=-1
end Ideal_BiasTee
Pump_dBm=16.0206
PumpFreq=4.75 GHz
PumpBias=1 V
HB:HB1 MaxOrder=10 Freq[1]=PumpFreq Order[1]=10 StatusLevel=2
Ideal_BiasTee:Tee1  Pump_RF Bias_DC OUT
Port:Pump Pump_RF 0 Num=1 Z=50 Ohm P[1]=polar(dbmtow(Pump_dBm),0) Freq[1]=PumpFreq    Noise=yes Vdc=0 V
V_Source:Bias Bias_DC 0 Type="V_DC" Vdc=PumpBias SaveCurrent=1
R:Load OUT 0 R=50 Ohm Noise=yes
"""


def test_ideal_bias_tee_netlist():
    tee.check_example_netlist(EXAMPLE)


@pytest.mark.parametrize(("before", "after"), [
    ("Mode=1", "Mode=-1"),
    ("Mode=-1", "Mode=0"),
    ("Pump_RF Bias_DC OUT", "Bias_DC Pump_RF OUT"),
    ("Vdc=0 V", "Vdc=PumpBias"),
    ("Bias_DC 0", "Pump_RF 0"),
    ("Vdc=PumpBias", "Vdc=0 V"),
    ("R:Load", "R:Extra Pump_RF OUT R=50 Ohm\nR:Load"),
])
def test_example_rejects_wrong_bias_path(before, after):
    with pytest.raises(ValueError):
        tee.check_example_netlist(EXAMPLE.replace(before, after))


def test_hb_skill_routes():
    for skill in ("keysight-ads-schematic", "keysight-ads-simulation", "diode-isolator-design-workflow"):
        entry = (SKILLS / skill / "SKILL.md").read_text(encoding="utf-8")
        assert "#ideal-bias-tee" in entry and "V_DC" in entry and "Vdc" in entry
    reference = SKILLS / "keysight-ads-simulation/references/nonlinear-rf-workflows.md"
    guide = reference.read_text(encoding="utf-8")
    assert "## Ideal bias tee" in guide
    assert "ideal_bias_tee.py" in guide
    assert "| `Vdc` | `0 V` | `0 V` |" in guide
