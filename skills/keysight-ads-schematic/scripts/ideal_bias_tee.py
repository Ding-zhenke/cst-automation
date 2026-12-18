"""Create a reusable ADS HB bias tee and an optional, unsolved example workspace."""

from __future__ import annotations

import argparse
import os
from pathlib import Path


CELL = "Ideal_BiasTee"
LIBRARY = "BiasTee_lib"
BENCH = "HB_BiasTee"
PORTS = ("RF", "DC", "RF_DC")
BRANCHES = {"DC_Block": ("RF", "1"), "DC_Feed": ("DC", "-1")}


def _pin(instance, number):
    return instance.inst_term_numbered(number).inst_pins[0].snap_point


def _ports(design, locations):
    for number, (name, xy, angle) in enumerate(zip(PORTS, locations, (180, -90, 0), strict=True), 1):
        term = design.add_numbered_term(design.find_or_add_net(name), name, number)
        design.add_pin(term, design.add_dot_for_pin(xy), angle=angle, add_annot=not design.is_symbol)


def _component(design, library, cell, name, xy, angle=0, **parameters):
    from keysight.ads.de import db_uu as db

    inst = design.add_instance((library, cell, "symbol"), xy, name=name, angle=angle)
    for key, value in parameters.items():
        param = inst.parameters[key]
        param.value = value
        param.no_plot = False
    if parameters:
        annot = db.AnnotData(inst)
        annot.max_rows = len(parameters) + 3
        inst.update_item_annotation(annot)
    return inst


def _draw_child(design):
    rf, dc, output = (-3, 0), (0, -2.5), (1.5, 0)
    _ports(design, (rf, dc, output))
    block = _component(design, "ads_rflib", "DC_Block", "Block1", (-2.25, 0), Mode="1")
    feed = _component(design, "ads_rflib", "DC_Feed", "Feed1", (0, -1.75), 90, Mode="-1")
    junction = (0, 0)
    design.add_wire([rf, _pin(block, 1)])
    design.add_wire([_pin(block, 2), junction])
    design.add_wire([dc, _pin(feed, 1)])
    design.add_wire([_pin(feed, 2), junction])
    design.add_wire([junction, output])


def _draw_symbol(symbol):
    from keysight.ads import ael
    from keysight.ads.de import db_uu as db

    _ports(symbol, ((0, 0), (1.5, -1.25), (3, 0)))
    body = ael.call.db_get_layerid_for_symbol_body(symbol)
    symbol.add_rectangle(body, (0.25, -1), (2.75, 0.5))
    for line in (
        [(0, 0), (1, 0)], [(1, -0.17), (1, 0.17)],
        [(1.125, -0.17), (1.125, 0.17)], [(1.125, 0), (3, 0)],
        [(1.5, 0), (1.5, -0.25)], [(1.5, -0.75), (1.5, -1.25)],
    ):
        symbol.add_line(body, line)
    for y in (-0.25, -0.5):
        symbol.add_arc(body, (1.5, y - 0.125), (1.5, y), -180)
    for name, xy in (("RF", (0.58, 0.23)), ("DC", (1.18, -0.78)), ("RF+DC", (2.25, 0.23))):
        symbol.add_text(body, name, xy, "Arial", 0.15, db.TextAlignment.CENTER_CENTER)


def _validate_child(schematic, symbol):
    for view in (schematic, symbol):
        pins = sorted((t.number, t.name, t.net.name, len(t.pins)) for t in view.terms)
        if pins != [(i, name, name, 1) for i, name in enumerate(PORTS, 1)]:
            raise ValueError(f"Unexpected {CELL} terminal map: {pins}")
    if sorted(i.cell_name for i in schematic.instances) != sorted(BRANCHES):
        raise ValueError(f"Unexpected components in {CELL}")
    for inst in schematic.instances:
        source, mode = BRANCHES[inst.cell_name]
        nodes = {inst.inst_term_numbered(n).net.name for n in (1, 2)}
        if (
            inst.library_name != "ads_rflib"
            or nodes != {source, "RF_DC"}
            or inst.parameters["Mode"].value != mode
            or inst.parameters["Gain"].value
        ):
            raise ValueError(f"Unexpected {inst.cell_name} mode or connection: {nodes}")


def ensure_bias_tee(library):
    """Create once in an open ADS library. Verify existing namesakes before reuse."""
    from keysight.ads import de
    from keysight.ads.de import db_uu as db

    name = f"{library.name}:{CELL}"
    if not library.cell_exists(CELL):
        for create, view, draw in (
            (db.create_schematic, "schematic", _draw_child),
            (db.create_symbol, "symbol", _draw_symbol),
        ):
            design = create(f"{name}:{view}")
            with de.db.Transaction(design, f"Create {CELL} {view}") as txn:
                draw(design)
                txn.commit()
            design.save_design()
    _validate_child(db.open_design(name + ":schematic"), db.open_design(name + ":symbol"))
    return library.name, CELL, "symbol"


def _example(top, master):
    settings = top.add_var_instance((-4, 3.25), "Drive")
    settings.vars["Pump_dBm"] = "16.0206"
    settings.vars["PumpFreq"] = "4.75 GHz"
    settings.vars["PumpBias"] = "1 V"
    if "X" in settings.vars:
        del settings.vars["X"]
    _component(
        top, "ads_simulation", "HarmonicBalance", "HB1", (0, 3.25),
        Freq=["PumpFreq"], Order=["10"], MaxOrder="10",
    )
    tee = top.add_instance(master, (0, 0), name="Tee1")
    tee.move_annotation((0.75, 2.5))
    pump = _component(
        top, "ads_sources", "P_1Tone", "Pump", (-4, 0), -90,
        Num="1", Z="50 Ohm", P="polar(dbmtow(Pump_dBm),0)", Freq="PumpFreq", Vdc="0 V",
    )
    bias = _component(top, "ads_sources", "V_DC", "Bias", (1.5, -2.5), -90, Vdc="PumpBias")
    load = _component(top, "ads_rflib", "R", "Load", (4.5, 0), -90, R="50 Ohm")
    paths = ((pump, "Pump_RF"), (bias, "Bias_DC"), (load, "OUT"))
    for n, (device, node) in enumerate(paths, 1):
        top.add_wire([_pin(tee, n), _pin(device, 1)]).add_wire_label(node)
        _component(top, "ads_rflib", "GROUND", f"G{n}", _pin(device, 2), -90)


def check_example_netlist(text: str):
    """Check the emitted ADS 2026 reference circuit, including both ideal Short modes."""
    lines = [" ".join(line.split()) for line in text.splitlines()]
    for expected in (
        "define Ideal_BiasTee ( RF DC RF_DC )",
        "Short:Block1 RF RF_DC Mode=1",
        "Short:Feed1 DC RF_DC Mode=-1",
        "Ideal_BiasTee:Tee1 Pump_RF Bias_DC OUT",
        "R:Load OUT 0 R=50 Ohm",
        "PumpBias=1 V",
        "PumpFreq=4.75 GHz",
        "Pump_dBm=16.0206",
        "HB:HB1 MaxOrder=10 Freq[1]=PumpFreq Order[1]=10",
    ):
        if sum(line == expected or line.startswith(expected + " ") for line in lines) != 1:
            raise ValueError(f"Expected one netlist entry for {expected}")
    (pump,) = [line for line in lines if line.startswith("Port:")]
    (bias,) = [line for line in lines if line.startswith("V_Source:")]
    expected_pump = (
        "Port:Pump Pump_RF 0 Num=1 Z=50 Ohm P[1]=polar(dbmtow(Pump_dBm),0) Freq[1]=PumpFreq "
    )
    if not pump.startswith(expected_pump) or " Vdc=0 V " not in pump + " ":
        raise ValueError(f"Check pump power, impedance and zero offset: {pump}")
    if not (bias + " ").startswith('V_Source:Bias Bias_DC 0 Type="V_DC" Vdc=PumpBias '):
        raise ValueError(f"Check independent DC injection: {bias}")
    if text.count("Vdc=") != 2 or sum(line.startswith("R:") for line in lines) != 1:
        raise ValueError("Check for duplicate offsets or extra series resistance")


def create_example(path: Path):
    """Build only in a fresh workspace, then reopen it and check its netlist."""
    from keysight.ads import de
    from keysight.ads.de import db_uu as db

    path = path.resolve()
    if path.exists():
        raise FileExistsError(path)
    if de.workspace_is_open():
        raise RuntimeError("Run the example in a fresh ADS Python process.")
    cwd = Path.cwd()
    try:
        de.create_workspace(path)
        workspace = de.open_workspace(path)
        try:
            lib = de.create_new_library(LIBRARY, path / LIBRARY)
            workspace.add_library(lib.name, lib.path, de.LibraryMode.NON_SHARED)
            master = ensure_bias_tee(lib)
            name = f"{LIBRARY}:{BENCH}:schematic"
            top = db.create_schematic(name)
            with de.db.Transaction(top, "Connect independent RF and DC sources") as txn:
                _example(top, master)
                txn.commit()
            top.save_design()
            before = top.generate_netlist()
            check_example_netlist(before)
            (path / "data" / "HB_BiasTee.ckt").write_text(before, encoding="utf-8")
        finally:
            workspace.close()
        workspace = de.open_workspace(path)
        try:
            child = db.open_design(f"{LIBRARY}:{CELL}:schematic")
            _validate_child(child, db.open_design(f"{LIBRARY}:{CELL}:symbol"))
            top = db.open_design(name)
            if before != top.generate_netlist():
                raise ValueError("Netlist changed after reopening the workspace")
            for inst, param, value in (("Pump", "Vdc", "0 V"), ("Bias", "Vdc", "PumpBias")):
                saved = top.get_instance(inst).parameters[param]
                if saved.value != value or saved.no_plot:
                    raise ValueError(f"Check saved {inst}.{param} and its annotation")
            print(f"Verified {path} / {name} after reopening. No simulation started.")
        finally:
            workspace.close()
    finally:
        os.chdir(cwd)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("workspace", type=Path, help="New example workspace path")
    create_example(parser.parse_args().workspace)
