"""Compare selected evidence from two project workflow.json files, offline."""
import argparse
import csv
import hashlib
import json
import re
import sys
from decimal import Decimal
from pathlib import Path

from check_workflow import json_pointer


def _digest(path):
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def _netlist(path):
    """Index definitions with their local scope. Preserve expressions verbatim."""
    text = re.sub(r"\\[ \t]*\r?\n", " ", path.read_text(encoding="utf-8-sig"))
    scope = "$top"
    condition_depth = 0
    items = {}
    scopes = {scope}
    for line in text.splitlines():
        line = line.strip()
        if line.startswith((";", "#")):
            continue
        define = re.match(r"(?i)^define\s+(\S+?)\s*\(", line)
        if define:
            scope = define[1]
            scopes.add(scope)
            continue
        if re.fullmatch(r"(?i)end(?:\s+\S+)?", line):
            scope = "$top"
            continue
        if re.match(r"(?i)^if\s*\(", line):
            condition_depth += 1
        if re.match(r"(?i)^endif\b", line):
            condition_depth -= 1
        param = re.fullmatch(r"([A-Za-z_]\w*)\s*=\s*(.+)", line)
        element = re.match(r'^("[^"]+"|[\w.$-]+):\s*([\w.$-]+)\s+(.*)$', line)
        if param:
            key = ("parameter", scope, param[1])
            value = re.split(r"\s+(?:opt|tune)\s*\{", param[2], flags=re.I)[0].strip()
        elif element:
            key = ("instance", scope, element[2])
            args = re.split(r"(?:^|\s+)(?=[\w[\].]+\s*=)", element[3], maxsplit=1)
            value = {"type": element[1].strip('"'), "pins": args[0].split(),
                     "attributes": args[1] if len(args) > 1 else ""}
        else:
            continue
        items.setdefault(key, []).append((condition_depth, value))
    # A definition can survive removal of its last instance from the top design.
    reachable = {"$top"}
    pending = ["$top"]
    while pending:
        parent = pending.pop()
        for (kind, owner, _), entries in items.items():
            if kind == "instance" and owner == parent and len(entries) == 1 and not entries[0][0]:
                child = entries[0][1]["type"]
                if child in scopes and child not in reachable:
                    reachable.add(child)
                    pending.append(child)
    return items, reachable


def _quantity(value, unit):
    """Compare literal measurements in the declared unit; expressions stay unknown."""
    scales = {"m": ("length", 1), "mm": ("length", "0.001"), "um": ("length", "0.000001"),
              "nm": ("length", "1e-9"), "Hz": ("frequency", 1), "MHz": ("frequency", "1e6"),
              "GHz": ("frequency", "1e9"), "V": ("voltage", 1), "mV": ("voltage", "0.001"),
              "dBm": ("dBm", 1), "Ohm": ("resistance", 1)}
    match = re.fullmatch(r"\s*([+-]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][+-]?\d+)?)\s*([a-zA-ZµΩ]*)\s*", str(value))
    if not match or unit not in scales:
        raise ValueError(f"Expected a measured literal in {unit}: {value!r}")
    native = (match[2] or unit).replace("µ", "u").replace("Ω", "Ohm")
    if native not in scales or scales[native][0] != scales[unit][0]:
        raise ValueError(f"Incompatible units {native!r} and {unit!r}")
    number = Decimal(match[1]) * Decimal(scales[native][1]) / Decimal(scales[unit][1])
    return f"{format(number.normalize(), 'f')} {unit}"


def read_candidate(workflow):
    workflow = Path(workflow).resolve()
    config = json.loads(workflow.read_text(encoding="utf-8-sig"))
    project = config["identity"]["project_id"]
    spec = config["comparison"]
    if not isinstance(spec["fields"], dict) or not spec["fields"]:
        raise ValueError("comparison.fields requires named evidence selectors")
    base = workflow.parent
    net = (base / spec["netlist"]).resolve() if spec.get("netlist") else None
    index, reachable = _netlist(net) if net else ({}, set())
    hashes = {}

    def evidence(path):
        path = path.resolve()
        if path not in hashes:
            hashes[path] = _digest(path)
        return {"path": str(path), "sha256": hashes[path]}

    fields = {}
    for name, selector in spec["fields"].items():
        try:
            kind = selector["kind"]
            if kind in ("parameter", "instance", "network"):
                if net is None:
                    raise ValueError("Netlist required")
                scope = selector.get("scope", "$top")
                if scope not in reachable:
                    raise ValueError(f"Cell {scope} is absent or has no verified top-level instance")
                key = ("instance" if kind == "network" else kind, scope, selector["name"])
                found = index.get(key, [])
                ref = evidence(net)
                if kind == "instance" and not found and selector.get("allow_absent") is True:
                    value = {"present": False}
                else:
                    if len(found) != 1 or found[0][0]:
                        raise ValueError(f"{key}: expected one unconditional definition, found {len(found)}")
                    value = found[0][1]
                if kind == "network":
                    match = re.search(r'(?:^|\s)File\s*=\s*"([^"]+)"', value["attributes"], re.I)
                    if not match:
                        raise ValueError("A literal Touchstone File is required")
                    network = ((base / spec.get("netlist_cwd", str(net.parent))) / match[1]).resolve()
                    suffix = re.fullmatch(r"\.s(\d+)p", network.suffix, re.I)
                    if not suffix:
                        raise ValueError("Expected an .sNp file")
                    ref = {"netlist": ref, "network": evidence(network)}
                    value = {"nports": int(suffix[1]), "sha256": hashes[network],
                             "type": value["type"], "pins": value["pins"],
                             "attributes": (value["attributes"][:match.start()] + " " +
                                            value["attributes"][match.end():]).strip()}
                if kind in ("network", "instance") and value.get("present") is not False:
                    value = dict(value, scope=scope)
            elif kind in ("json", "csv"):
                path = base / selector["path"]
                ref = evidence(path)
                if kind == "json":
                    value = json_pointer(json.loads(path.read_text(encoding="utf-8-sig")), selector["pointer"])
                    if "key" in selector:
                        matches = [r for r in value if r[selector["key"]] == selector["row"]]
                        if len(matches) != 1:
                            raise ValueError("Expected one matching JSON record")
                        value = matches[0][selector["column"]]
                else:
                    with path.open(encoding="utf-8-sig", newline="") as stream:
                        rows = [row for row in csv.DictReader(stream)
                                if row[selector["key"]] == selector["row"]]
                    if len(rows) != 1:
                        raise ValueError("Expected one matching CSV row")
                    value = rows[0][selector["column"]]
                if value is None or value == "":
                    raise ValueError("Evidence value is empty")
            else:
                raise ValueError(f"Unknown selector kind {kind!r}")
            if "unit" in selector:
                value = _quantity(value, selector["unit"])
            fields[name] = {"value": value, "source": ref}
        except (KeyError, IndexError, TypeError, ValueError, OSError) as exc:
            fields[name] = {"unresolved": str(exc)}
    return {"project_id": project, "workflow": evidence(workflow), "fields": fields}


def compare_candidates(left, right):
    """Read both workflows and classify the union of the requested fields."""
    a, b = read_candidate(left), read_candidate(right)
    rows = {}
    for name in sorted(set(a["fields"]) | set(b["fields"])):
        one = a["fields"].get(name, {"unresolved": "No selector"})
        two = b["fields"].get(name, {"unresolved": "No selector"})
        if "unresolved" in one or "unresolved" in two:
            status = "unresolved"
        else:
            status = "same" if one["value"] == two["value"] else "changed"
        rows[name] = {"status": status, "baseline": one, "candidate": two}
    return {"baseline": a["project_id"], "candidate": b["project_id"],
            "workflows": [a["workflow"], b["workflow"]], "fields": rows}


def markdown(report):
    def cell(field):
        value = field.get("value", field.get("unresolved"))
        if isinstance(value, dict) and "pins" in value:
            value = f"{value['scope']} / {value['type']} ({', '.join(value['pins'])}) " + (
                value.get("sha256", "")[:12] + " " + value.get("attributes", "")).strip()
        elif not isinstance(value, str):
            value = json.dumps(value, ensure_ascii=False)
        return value.replace("|", r"\|").replace("\n", " ")

    lines = ["| Field | Baseline | Candidate | Comparison |", "|---|---|---|---|"]
    for name, row in report["fields"].items():
        lines.append(f"| {cell({'value': name})} | {cell(row['baseline'])} | {cell(row['candidate'])} | {row['status']} |")
    # The preview uses exactly the ordered pins reported above. Net names are local to a cell.
    for side in ("baseline", "candidate"):
        graph = []
        nets = {}
        for number, (name, row) in enumerate(report["fields"].items()):
            value = row[side].get("value")
            if not isinstance(value, dict) or not {"pins", "scope", "type"} <= value.keys():
                continue
            def label(text):
                return "".join(c if c.isalnum() or c in " _.-" else f"#{ord(c)};" for c in text)
            graph.append(f'  c{number}["{label(name)} ({label(value["type"])})"]')
            for pin, net in enumerate(value["pins"], 1):
                key = (value["scope"], net)
                if key not in nets:
                    nets[key] = len(nets)
                    graph.append(f'  n{nets[key]}(["{label(key[0])} / {label(net)}"])')
                graph.append(f"  c{number} ---|{pin}| n{nets[key]}")
        if graph:
            lines.extend(["", f"### {side.title()} connections", "", chr(96)*3 + "mermaid",
                          "flowchart LR", *graph, chr(96)*3])
    return "\n".join(lines)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("baseline", type=Path)
    parser.add_argument("candidate", type=Path)
    parser.add_argument("--format", choices=["json", "markdown"], default="json")
    args = parser.parse_args(argv)
    try:
        report = compare_candidates(args.baseline, args.candidate)
    except (OSError, ValueError, KeyError, TypeError) as exc:
        parser.exit(2, f"Invalid comparison input: {exc}\n")
    print(markdown(report) if args.format == "markdown" else json.dumps(report, indent=2, ensure_ascii=False))
    return int(any(row["status"] == "unresolved" for row in report["fields"].values()))


if __name__ == "__main__":
    sys.exit(main())
