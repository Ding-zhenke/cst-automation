"""One-shot UU transport and ADS-only compute controller. No ADS import locally."""
from __future__ import annotations

import argparse
from contextlib import ExitStack, contextmanager
import json
from pathlib import Path, PureWindowsPath
import re
import sys
import time
import uuid
from zipfile import ZipFile

SCRIPTS = Path(__file__).resolve().parent
if (SCRIPTS / "ads_batch.py").is_file():
    sys.path.insert(0, str(SCRIPTS))
    import ads_batch as batch
else:
    sys.path.insert(0, str(SCRIPTS.parents[2]))
    from cst_automation import ads_batch as batch


WORKER_FILES = ("run_uu_node.ps1", "invoke_ads_python.ps1", "invoke_hidden.ps1",
                "ads_preflight.py", "run_ads_batch.py", "run_circuit_simulation.py",
                "ads_common.py", "analyze_dataset.py", "diagnose_logs.py")


def _root(value):
    # This is the only user-selected path used in a terminal command.
    if not isinstance(value, str) or not re.fullmatch(r"[A-Za-z]:\\(?:[A-Za-z0-9_-]+\\)*[A-Za-z0-9_-]+", value):
        raise ValueError("Use an existing short local Windows folder, e.g. D:\\Jobs")
    return PureWindowsPath(value)


def _address(target, job):
    if not re.fullmatch("[0-9a-f]{32}", job):
        raise ValueError("Invalid batch ID")
    return _root(target["folder"]) / ("ads_" + job)


def _package(directory, record, key, target):
    info = record["resources"][key]
    job = record["batch"]
    package = directory / "out" / key / _address(target, job).name
    package.mkdir(parents=True)
    archive = package / "payload.zip"
    with ZipFile(archive, "x") as z:
        for name in WORKER_FILES:
            z.write(SCRIPTS / name, name)
        z.write(batch.__file__, "ads_batch.py")
        z.writestr("job.json", json.dumps(dict(batch=job, resource=key, sha256=info["sha256"],
                                               ads_root=target.get("ads_root"))))
        z.write(directory / f"{key}.zip", f"q/{job}/{key}/request/packet.zip")
    return batch._digest(archive)


def prepare(plan, run):
    targets = batch._json(plan)["resources"]
    for key, target in targets.items():
        if (not isinstance(target, dict) or set(target) - {"device", "folder", "ads_root"}
                or not isinstance(target.get("device"), str) or not target["device"].strip()):
            raise ValueError(f"Invalid UU target for {key}")
        _root(target["folder"])
        if "ads_root" in target and not re.fullmatch(r"[a-zA-Z]:\\[^:*?\"<>|\r\n]+", target["ads_root"]):
            raise ValueError("ADS root must be a local installation")
    record = batch.prepare(plan, run, local_queue=run / "in")
    nodes = {}
    for key, info in record["resources"].items():
        # The inbox is local; no remote path is mounted on the coordinator.
        batch._slot(info["queue"], record["batch"], key).mkdir(parents=True)
        target = targets[key]
        digest = _package(run, record, key, target)
        nodes[key] = dict(target=target, sha256=digest, state="prepared")
    state = {"batch": record["batch"], "nodes": nodes}
    _checkpoint(run, state)
    return state


def _checkpoint(run, state):
    tmp = run / ("uu-" + uuid.uuid4().hex + ".tmp")
    batch._save(tmp, state)
    tmp.replace(run / "uu.json")


def _remote_command(peer, target, job, digest, start):
    """Fixed, idempotent status probe or one launch of the locally built archive."""
    remote = _address(target, job)
    if not re.fullmatch("[0-9a-f]{64}", digest):
        raise ValueError("Invalid package digest")
    token = uuid.uuid4().hex[:12]
    peer.line(f"$ad='{remote}';$az=$ad+'\\payload.zip';$aw=$ad+'\\worker';$ar='unknown'")
    if start:
        peer.line(f"$ah='{digest}'")
        peer.line("$ag=$false;$af=$null;$asum=[Security.Cryptography.SHA256]::Create()")
        peer.line("try{$af=[IO.File]::OpenRead($az);$ag=([BitConverter]::ToString($asum.ComputeHash($af)).Replace('-','') -eq $ah)}catch{}finally{$asum.Dispose()}")
        peer.line("$ac=$false;if($ag){try{$null=New-Item -ItemType Directory -Path $aw -ErrorAction Stop;$ac=$true}catch{}}")
        peer.line("$ax=$false;if($ac){try{Add-Type -AssemblyName System.IO.Compression.FileSystem -ErrorAction Stop;"
                  "[IO.Compression.ZipFile]::ExtractToDirectory($az,$aw);$ax=$true}catch{}};if($af){$af.Dispose()}")
        peer.line("$ae=(Get-Command pwsh.exe -CommandType Application -ErrorAction SilentlyContinue | Select-Object -First 1).Source;"
                  "if(!$ae){$ae=(Get-Process -Id $PID).Path}")
        peer.line("$ap=$null;if($ax){$ap=Start-Process -FilePath $ae "
                  "-ArgumentList @('-NoProfile','-NonInteractive','-File',($aw+'\\run_uu_node.ps1')) "
                  "-WindowStyle Hidden -RedirectStandardError ($ad+'\\launch.err') -PassThru}")
        peer.line("if($ap){$ar='running';$ap.Id | Set-Content -LiteralPath ($ad+'\\pid.txt')}")
    peer.line("if(Test-Path -LiteralPath ($ad+'\\result\\node.json')){$ar='ready'}"
              "elseif(Test-Path -LiteralPath ($ad+'\\pid.txt')){"
              "$ai=[int](Get-Content -LiteralPath ($ad+'\\pid.txt'));"
              "if(Get-Process -Id $ai -ErrorAction SilentlyContinue){$ar='running'}else{$ar='stopped'}}")
    peer.line("Write-Output ('ADS'+'" + token + ":'+$ar+';')")
    return peer.wait("ADS" + token + r":(ready|running|unknown|stopped);", timeout=120, compact=True)[1]


class UU:
    """Adapter for the installed UU File Bridge 0.8.10; use in its own process."""

    def __init__(self, scripts, check_peer):
        sys.path.insert(0, str(scripts.resolve()))
        import bridge
        if Path(bridge.__file__).resolve() != (scripts / "bridge.py").resolve():
            raise RuntimeError("Unexpected UU adapter")
        self.api = bridge
        self.peer = check_peer

    def _invoke(self, report, *args):
        self.api.run(self.api.parser().parse_args(args), report)
        report["ok"] = True
        route = report["route"]
        if route["policy"] != "direct-only" or route["alert"] is not False or not route["samples"]:
            raise RuntimeError("Missing direct-route evidence")

    def doctor(self):
        report = {}
        self._invoke(report, "doctor")
        if not (report.get("logged_in") and report.get("terminal_available")):
            raise RuntimeError("UU login or terminal unavailable")

    @contextmanager
    def _client(self):
        import direct
        with ExitStack() as stack:
            try:
                direct.system_check()
            except direct.ManualProxy:
                import route_check
                cli, guard = stack.enter_context(route_check.guarded_client({}, False, verify=True))
            else:
                guard = stack.enter_context(direct.DirectGuard())
                cli = self.api.cli_path()
            guard.ensure()
            yield cli, guard
            guard.poll()
            guard.ensure()

    def resolve(self, name):
        self._invoke({}, "plan", "--device", name)
        with self._client() as (cli, guard):
            device = self.api.resolve(self.api.devices(cli), name)
            guard.ensure()
            return device["id"]

    def transfer(self, op, device, source, dest, report):
        self._invoke(report, op, "--device", device, "--source", str(source), "--dest", str(dest),
                     "--native-background", "--restore-panel", "--wait-idle", "90",
                     *(["--check-peer"] if self.peer else []))
        panel = report.get("panel", {})
        if not (report["transport"] == "uu-native-background" and report["stage"] == "verified"
                and report["receipt"]["verified"] and report["disconnected"]
                and report["terminal_release"] == "closed"
                and report["panel_release"] == ("preserved" if panel.get("panelAction") == "bound" else "closed")
                and report.get("panel_guard", "released") == "released"
                and not report.get("session_panel_activations")
                and not any(panel.get(k) for k in ("uuActivationEvents", "uuForegroundSamples",
                                                   "panelForegroundSamples"))
                and not report.get("cleanup_errors")
                and (not self.peer or (report["peer_monitor_closed"] and report["peer_route"]["samples"] > 0))):
            raise RuntimeError("UU transfer or session release unverified")

    def control(self, item, job, start, report):
        api = self.api
        token = uuid.uuid4().hex
        report.update(stage="connecting", check_peer=self.peer)
        with self._client() as (cli, guard), api.exclusive(), api.task_resources(report) as stack:
            device = api.resolve(api.devices(cli), item["device_id"])
            api.wait_idle(cli, device, token, guard, report, 90)
            peer = api._connect(stack, cli, device, token, guard, report)
            if self.peer:
                from peer_monitor import peer_watch
                check = stack.enter_context(peer_watch(peer, token, report, 180))
            else:
                check = guard.ensure
            check()
            report["stage"] = "launch" if start else "status"
            status = _remote_command(peer, item["target"], job, item["sha256"], start)
            check()
            report.update(status=status, samples=guard.count, policy="direct-only")
        if not report.get("disconnected"):
            raise RuntimeError("UU ADS terminal release unconfirmed")
        return status


def _advance(run, state, link, wait, launch):
    job = state["batch"]
    nodes = state["nodes"]
    link.doctor()
    if launch:
        for item in nodes.values():
            item["device_id"] = link.resolve(item["target"]["device"])
        if len({n["device_id"] for n in nodes.values()}) != len(nodes):
            raise ValueError("Use one resource per UU machine")
        for key, item in nodes.items():
            target = item["target"]
            package = run / "out" / key / _address(target, job).name
            if (list(package.iterdir()) != [package / "payload.zip"]
                    or batch._digest(package / "payload.zip") != item["sha256"]):
                raise ValueError("Changed outgoing files")
            item.update(state="sending", push={})
            _checkpoint(run, state)
            link.transfer("push", item["device_id"], package, _root(target["folder"]), item["push"])
            item.update(state="starting", start={})
            _checkpoint(run, state)
            item["state"] = link.control(item, job, True, item["start"])
            _checkpoint(run, state)
            if item["state"] not in {"ready", "running"}:
                raise RuntimeError(f"Unconfirmed launch on {key}, inspect original batch")

    deadline = time.monotonic() + wait
    while True:
        for key, item in nodes.items():
            if item["state"] in {"starting", "running", "unknown", "stopped"}:
                item["probe"] = {}
                item["state"] = link.control(item, job, False, item["probe"])
                _checkpoint(run, state)
            if item["state"] == "ready":
                slot = batch._slot(run / "in", job, key)
                staging = slot / "delivery"
                staging.mkdir()
                source = _address(item["target"], job) / "result"
                item.update(state="receiving", pull={})
                _checkpoint(run, state)
                link.transfer("pull", item["device_id"], source, staging, item["pull"])
                item["state"] = "verified"
                _checkpoint(run, state)
            if item["state"] == "verified":
                slot = batch._slot(run / "in", job, key)
                if not (slot / "result").exists():
                    (slot / "delivery" / "result").rename(slot / "result")
                item["state"] = "received"
                _checkpoint(run, state)
        remaining = deadline - time.monotonic()
        if remaining <= 0 or not any(n["state"] == "running" for n in nodes.values()):
            break
        time.sleep(min(remaining, 15))


def coordinate(run, link, *, plan=None, wait=3600):
    run = Path(run).resolve()
    state = prepare(plan, run) if plan else batch._json(run / "uu.json")
    if state["batch"] != batch._json(run / "batch.json")["batch"]:
        raise ValueError("Changed batch identity")
    try:
        if plan or any(n["state"] in {"ready", "running", "starting", "unknown", "stopped", "verified"}
                       for n in state["nodes"].values()):
            _advance(run, state, link, wait, plan is not None)
    finally:
        _checkpoint(run, state)
    report = batch.collect(run)
    for key, item in state["nodes"].items():
        info = report["resources"][key]
        info["uu_state"] = item["state"]
        if item["state"] == "received":
            path = run / "in" / state["batch"] / key / "result"
            info["node"] = batch._json(path / "node.json")
            if info["node"]["phase"] != "complete":
                info.update(state="error", error=f"Check node diagnostics in {path}")
        elif item["state"] != "running":
            info.update(state="error", error="Check original delivery or launch receipt in uu.json")
    return report


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run", type=Path)
    parser.add_argument("--plan", type=Path, help="New batch only. Omit to collect an existing batch.")
    parser.add_argument("--uu-scripts", type=Path, required=True)
    parser.add_argument("--check-peer", action="store_true")
    parser.add_argument("--wait", type=int, default=3600)
    args = parser.parse_args(argv)
    link = UU(args.uu_scripts, args.check_peer)
    try:
        report = coordinate(args.run, link, plan=args.plan, wait=args.wait)
    except link.api.UU105 as exc:
        report = {}
        exc.record(report)
        print(json.dumps(report, ensure_ascii=False))
        return 105
    except Exception as exc:
        print(json.dumps({"error": str(exc), "run": str(args.run)}, ensure_ascii=False))
        return 2
    print(json.dumps(report, ensure_ascii=False, indent=2))
    states = {n["state"] for n in report["resources"].values()}
    if states & {"error", "failed"}:
        return 2
    return 0 if states == {"collected"} else 1


if __name__ == "__main__":
    raise SystemExit(main())
