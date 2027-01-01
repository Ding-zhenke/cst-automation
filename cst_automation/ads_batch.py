"""Exchange independent ADS netlists with explicitly selected compute hosts."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import re
import shutil
import tempfile
import time
import uuid
from zipfile import BadZipFile, ZIP_DEFLATED, ZipFile


def _json(path):
    return json.loads(Path(path).read_text(encoding="utf-8-sig"))


def _save(path, data):
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def _digest(path):
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _name(value):
    if (not isinstance(value, str) or not re.fullmatch(r"[A-Za-z][A-Za-z0-9_]{0,47}", value)
            or re.fullmatch(r"inputs|CON|PRN|AUX|NUL|COM\d|LPT\d", value, re.I)):
        raise ValueError(f"Invalid resource or case name: {value!r}")
    return value


def _unique(names):
    if not names or len({_name(n).lower() for n in names}) != len(names):
        raise ValueError("Expected unique names (case insensitive), at least one")


def _prepare(plan, local_queue=None):
    config = _json(plan)
    resources = config["resources"]
    cases = config["cases"]
    _unique(resources)
    _unique([case["id"] for case in cases])
    queues = {key: (Path(local_queue) if local_queue is not None else plan.parent / path).resolve()
              for key, path in resources.items()}
    for queue in queues.values():
        if local_queue is None and not queue.is_dir():
            raise NotADirectoryError(queue)

    groups = {key: [] for key in queues}
    assets = {}
    for case in cases:
        if set(case) - {"id", "resource", "netlist", "files", "block"}:
            raise ValueError(f"Unknown fields in case {case['id']}")
        node = case.get("resource", min(groups, key=lambda k: len(groups[k])))
        if node not in groups:
            raise ValueError(f"Unknown resource: {node}")
        if "block" in case and (not isinstance(case["block"], str) or not case["block"].strip()):
            raise ValueError(f"Expected a non-empty dataset block for {case['id']}")
        text = (plan.parent / case["netlist"]).read_text(encoding="utf-8-sig")
        if not text.strip():
            raise ValueError(f"Empty netlist for {case['id']}")
        # Only explicit, exact double-quoted references are portable.
        replacements = {}
        for literal, source in case.get("files", {}).items():
            token = f'"{literal}"'
            if not literal or '"' in literal or token not in text:
                raise ValueError(f"Missing quoted reference: {literal}")
            path = (plan.parent / source).resolve()
            if not re.fullmatch(r"\.[a-zA-Z0-9]{1,12}", path.suffix):
                raise ValueError(f"Expected a model or data file with extension: {path}")
            if path not in assets:
                assets[path] = _digest(path) + path.suffix.lower()
            replacements[token] = assets[path]
        text = re.sub(r'"[^"\r\n]*"', lambda m: (
            f'"../inputs/{replacements[m[0]]}"' if m[0] in replacements else m[0]), text)
        for match in re.finditer(
            r'(?i)(?:\bFile\s*=\s*|#include\s+)"([^"]+)"', text
        ):
            if match[1] not in {"../inputs/" + n for n in replacements.values()}:
                raise ValueError(f"Undeclared file reference: {match[1]}")
        groups[node].append((case["id"], case.get("block"), text, replacements))
    return queues, groups, {name: path for path, name in assets.items()}


def dispatch(plan, run):
    """Prepare the whole batch locally, then publish to each assigned share."""
    prepare(plan, run)
    return publish(run)


def prepare(plan, run, *, local_queue=None):
    """Build exactly the input packets needed by a transport, without publishing."""
    queues, groups, assets = _prepare(Path(plan).resolve(), local_queue)
    run = Path(run).resolve()
    run.mkdir(parents=True)
    batch = uuid.uuid4().hex
    nodes = {}
    for node, group in groups.items():
        if not group:
            continue
        packet = run / f"{node}.zip"
        cases = {key: block for key, block, _, _ in group}
        header = {"version": 1, "batch": batch, "resource": node, "cases": cases}
        with ZipFile(packet, "x", ZIP_DEFLATED, compresslevel=1) as z:
            z.writestr("request.json", json.dumps(header))
            for key, _, text, _ in group:
                z.writestr(f"{key}.net", text)
            for name in sorted({n for _, _, _, refs in group for n in refs.values()}):
                z.write(assets[name], f"inputs/{name}")
        netlists = {k: hashlib.sha256(text.encode("utf-8")).hexdigest()
                    for k, _, text, _ in group}
        nodes[node] = {"queue": str(queues[node]), "cases": cases, "netlists": netlists,
                       "sha256": _digest(packet), "bytes": packet.stat().st_size}
    record = {"batch": batch, "resources": nodes}
    _save(run / "batch.json", record)
    return record


def _slot(queue, batch, resource):
    if not re.fullmatch("[a-f0-9]{32}", batch):
        raise ValueError("Invalid batch ID")
    return Path(queue).resolve() / batch / _name(resource)


def _publish(source, slot, kind, sha256):
    """A directory rename exposes the packet and checksum together."""
    target = slot / kind
    if target.exists():
        if (_json(target / "receipt.json")["sha256"] != sha256
                or _digest(target / "packet.zip") != sha256):
            raise ValueError(f"Conflicting {kind} at {slot}")
        return
    slot.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=slot) as tmp:
        staged = Path(tmp) / kind
        staged.mkdir()
        shutil.copyfile(source, staged / "packet.zip")
        _save(staged / "receipt.json", {"sha256": sha256})
        staged.rename(target)


def publish(run):
    """Retry file delivery only, using the original packets."""
    run = Path(run)
    report = _json(run / "batch.json")
    for node, info in report["resources"].items():
        slot = _slot(info["queue"], report["batch"], node)
        try:
            packet = run / f"{node}.zip"
            if _digest(packet) != info["sha256"]:
                raise ValueError("Local request changed")
            _publish(packet, slot, "request", info["sha256"])
            info["state"] = "published"
        except (OSError, ValueError, KeyError, TypeError) as exc:
            info.update(state="error", error=str(exc))
    return report


def _unpack(packet, target, allowed):
    """Never use archive paths directly as destinations."""
    with ZipFile(packet) as z:
        seen = set()
        for item in z.infolist():
            name = item.filename
            if name in seen or not allowed(name):
                raise ValueError(f"Invalid archive member: {name}")
            seen.add(name)
            dest = target / name
            dest.parent.mkdir(exist_ok=True)
            with z.open(item) as src, dest.open("xb") as out:
                shutil.copyfileobj(src, out)
    return seen


def _run_case(runner, work, key, block):
    output = work / "jobs" / key
    started = time.monotonic()
    try:
        runner(workspace=None, design=None, netlist=work / f"{key}.net",
               output_dir=output, dataset_name=key, block=block)
    except Exception as exc:
        output.mkdir(parents=True, exist_ok=True)
        _save(output / "status.json", {"status": "failed", "return_code": 2,
                                        "fatal_errors": [f"{type(exc).__name__}: {exc}"]})
    return round(time.monotonic() - started, 4)


def _outputs(key):
    return ("status.json", f"{key}.net", f"{key}_simulator_input.net",
            f"{key}.ds", f"{key}.ckt.out", "logFile.txt")


def execute(queue, resource, batch, sha256, scratch, runner):
    """Claim exactly one trusted packet. A completed local return is reusable."""
    slot = _slot(queue, batch, resource)
    work = _slot(scratch, batch, resource)
    identity = {"version": 1, "resource": resource, "batch": batch, "request_sha256": sha256}
    result = work / "result.zip"
    if (work / "complete.json").exists():
        done = _json(work / "complete.json")
        if done["identity"] != identity or _digest(result) != done["sha256"]:
            raise ValueError("Local return does not match this request")
    else:
        if (slot / "claimed").exists() or (slot / "result").exists():
            raise FileExistsError(f"Already claimed, check original scratch directory: {slot}")
        work.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(dir=work.parent) as tmp:
            pending = Path(tmp) / "pending"
            pending.mkdir()
            shutil.copyfile(slot / "request" / "packet.zip", pending / "request.zip")
            if _digest(pending / "request.zip") != sha256:
                raise ValueError("Wrong request SHA-256")
            pending.rename(work)
        packet = work / "request.zip"
        with ZipFile(packet) as z:
            header = json.loads(z.read("request.json"))
        cases = header["cases"]
        _unique(cases)
        if header != {"version": 1, "batch": batch, "resource": resource, "cases": cases}:
            raise ValueError("Wrong request identity")
        expected = {f"{key}.net" for key in cases} | {"request.json"}
        members = _unpack(packet, work, lambda n: n in expected or
                          re.fullmatch(r"inputs/[0-9a-f]{64}\.[a-z0-9]{1,12}", n))
        if not expected <= members:
            raise ValueError("Missing netlist")
        for name in members - expected:
            if _digest(work / name) != Path(name).stem:
                raise ValueError(f"Input changed: {name}")
        # jobs/<case>/../inputs is the run-relative data root.
        jobs = work / "jobs"
        jobs.mkdir()
        if (work / "inputs").is_dir():
            (work / "inputs").rename(jobs / "inputs")
        (slot / "claimed").mkdir()
        elapsed = {key: _run_case(runner, work, key, block) for key, block in cases.items()}
        with ZipFile(result, "x", ZIP_DEFLATED, compresslevel=1) as z:
            z.writestr("result.json", json.dumps(dict(identity, seconds=elapsed)))
            for key in cases:
                for name in _outputs(key):
                    path = jobs / key / name
                    if path.is_file() and not path.is_symlink():
                        z.write(path, f"{key}/{name}")
        failed = [k for k in cases if _json(jobs / k / "status.json")["status"] != "ok"]
        done = {"identity": identity, "sha256": _digest(result), "seconds": elapsed,
                "failed": failed}
        _save(work / "complete.json", done)
    _publish(result, slot, "result", done["sha256"])
    return done


def _check_result(directory, batch, node, info):
    receipt = _json(directory / "result.json")
    if (receipt["version"] != 1 or receipt["batch"] != batch or receipt["resource"] != node
            or receipt["request_sha256"] != info["sha256"]
            or set(receipt["seconds"]) != set(info["cases"])):
        raise ValueError("Wrong result identity or case set")
    cases = {}
    for key in info["cases"]:
        folder = directory / _name(key)
        status = _json(folder / "status.json")
        state = status["status"]
        if state == "ok":
            submitted = (folder / f"{key}.net").read_text(encoding="utf-8")
            if hashlib.sha256(submitted.encode("utf-8")).hexdigest() != info["netlists"][key]:
                raise ValueError(f"Wrong returned netlist for {key}")
            metrics = status["metrics"]
            if (status["return_code"] != 0 or status["fatal_errors"]
                    or metrics["simulator"]["return_code"] != 0
                    or not metrics["dataset_inventory"]
                    or not all((folder / f"{key}.{ext}").stat().st_size
                               for ext in ("ds", "net", "ckt.out"))):
                raise ValueError(f"Incomplete evidence for {key}")
        elif state != "failed":
            raise ValueError(f"Unknown status for {key}")
        cases[key] = {"status": state, "seconds": receipt["seconds"][key]}
    return cases


def collect(run, *, wait=0):
    """Collect available resources independently. Keep failed cases for diagnosis."""
    run = Path(run).resolve()
    report = _json(run / "batch.json")
    results = run / "results"
    results.mkdir(exist_ok=True)
    deadline = time.monotonic() + wait
    while True:
        _collect_pending(report, results)
        remaining = deadline - time.monotonic()
        if remaining <= 0 or not any(item["state"] in {"pending", "claimed"}
                                     for item in report["resources"].values()):
            return report
        time.sleep(min(remaining, 2))


def _collect_pending(report, results):
    for node, info in report["resources"].items():
        if info.get("state") in {"collected", "failed", "error"}:
            continue
        try:
            target = results / _name(node)
            if not target.exists():
                # A queued or running node does not hold up its peers.
                slot = _slot(info["queue"], report["batch"], node)
                slot.stat()
                source = slot / "result"
                if not source.exists():
                    info["state"] = "claimed" if (slot / "claimed").exists() else "pending"
                    continue
                allowed = {"result.json"} | {
                    f"{_name(k)}/{name}" for k in info["cases"] for name in _outputs(k)}
                with tempfile.TemporaryDirectory(dir=results) as tmp:
                    packet = Path(tmp) / "result.zip"
                    shutil.copyfile(source / "packet.zip", packet)
                    digest = _json(source / "receipt.json")["sha256"]
                    if _digest(packet) != digest:
                        raise ValueError("Result checksum mismatch")
                    stage = Path(tmp) / "staged"
                    stage.mkdir()
                    _unpack(packet, stage, allowed.__contains__)
                    cases = _check_result(stage, report["batch"], node, info)
                    _save(stage / "checksums.json", {p.relative_to(stage).as_posix(): _digest(p)
                                                    for p in stage.rglob("*") if p.is_file()})
                    stage.rename(target)
            else:
                actual = {p.relative_to(target).as_posix(): _digest(p)
                          for p in target.rglob("*") if p.is_file() and p.name != "checksums.json"}
                if actual != _json(target / "checksums.json"):
                    raise ValueError("Collected files changed")
                cases = _check_result(target, report["batch"], node, info)
            failed = any(item["status"] == "failed" for item in cases.values())
            info.update(state="failed" if failed else "collected", outcomes=cases, path=str(target))
        except (OSError, ValueError, KeyError, TypeError, BadZipFile) as exc:
            info.update(state="error", error=str(exc))


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    send = commands.add_parser("dispatch")
    send.add_argument("plan", type=Path)
    send.add_argument("run", type=Path)
    commands.add_parser("publish").add_argument("run", type=Path)
    receive = commands.add_parser("collect")
    receive.add_argument("run", type=Path)
    receive.add_argument("--wait", type=int, default=0, help="maximum seconds to wait")
    args = parser.parse_args(argv)
    if args.command == "dispatch":
        report = dispatch(args.plan, args.run)
    elif args.command == "publish":
        report = publish(args.run)
    else:
        report = collect(args.run, wait=args.wait)
    print(json.dumps(report, ensure_ascii=False, indent=2))
    states = {n["state"] for n in report["resources"].values()}
    if "error" in states or "failed" in states:
        return 2
    return 1 if states & {"pending", "claimed"} else 0


if __name__ == "__main__":
    raise SystemExit(main())
