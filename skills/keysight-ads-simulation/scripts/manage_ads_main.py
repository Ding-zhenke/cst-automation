"""Use the installed ADS Agent Bridge from its isolated Python environment."""

import argparse
import json
import os
from pathlib import Path
import subprocess
import uuid


# Only inspect loaded contexts. Opening a design from disk misses pending edits.
INSPECT = r"""
def run(api, context):
    import os, re
    from keysight.ads import ael, de
    from keysight.ads.de import app
    designs = {}
    for kind in app.WindowType:
        if kind == app.WindowType.MAIN_WINDOW:
            continue
        for window in app.find_windows_by_type(kind):
            match = re.search(r"\[([^\[\]]+:[^\[\]]+:[^\[\]]+)\]", window.title)
            if not match:
                raise ValueError("Unverified window: " + window.title)
            name = match.group(1)
            ctx = ael.call.db_find_design_context_from_name(name, ael.decl.READ_ONLY_DSN_MODE)
            if ctx is None or not ael.call.de_get_windows_with_same_context(ctx):
                raise ValueError("Missing loaded context: " + name)
            designs[name] = int(ael.call.db_design_is_modified(ctx))
    return {"pid": os.getpid(), "workspace": str(de.active_workspace().path),
            "designs": designs}
"""


def managed_record(slot):
    path = Path(os.environ["ADS_AGENT_HOME"]) / "runtime" / f"managed-session-{slot}.json"
    return json.loads(path.read_text(encoding="utf-8"))


def inspect_designs(slot):
    from ads_agent_bridge.bridge_client import request
    from ads_agent_bridge.runtime_adapter import build_runtime, default_ledger_path
    from eda_bridge_runtime import RequestEnvelope

    record = managed_record(slot)
    selectors = {"profile": "de", "instance": record["instance_id"],
                 "version": record["product_version"], "workspace": record["workspace"]}
    capture = request("context_capture_workspace", {}, slot, "de")
    ref = capture["result"]["eda_context_ref"]
    response = build_runtime(default_ledger_path()).execute(RequestEnvelope(
        purpose="Check for unsaved ADS edits before switching Main",
        operation="native.execute", target={"eda": "keysight-ads", "context": ref["text"]},
        idempotency_key=uuid.uuid4().hex,
        payload={"plan": {
            "schema_version": "eda.native-program/v1", "mode": "live",
            "runtime": "ads.python.de", "effect": "observe",
            "program": {"language": "python", "source": INSPECT},
            "scope": {"resource_kind": "ads-workspace", "selectors": selectors,
                      "read_paths": [record["workspace"]], "write_paths": [], "artifacts": []},
            "transaction": {"strategy": "none", "promotion": "none",
                            "source_fingerprints": {}, "fresh_reopen": False},
            "validation": {"program": None, "required_artifacts": []},
            "limits": {"timeout_seconds": 20, "max_output_bytes": 65536},
        }},
    ))
    if response.status != "passed":
        raise RuntimeError(response.error)
    return response.result["data"]["bridge"]["program_result"]


def process_table():
    query = ("$ErrorActionPreference='Stop'; "
             "[Console]::OutputEncoding=[Text.Encoding]::UTF8; "
             "Get-CimInstance Win32_Process | Select-Object ProcessId,ParentProcessId,Name "
             "| ConvertTo-Json -Compress")
    raw = subprocess.check_output(
        ["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", query],
        creationflags=subprocess.CREATE_NO_WINDOW, timeout=20,
    )
    return {p["ProcessId"]: (p["ParentProcessId"], p["Name"].lower())
            for p in json.loads(raw)}


def idle_dds_pids(table, pid):
    root, name = table[pid]
    if name != "hpeesofde.exe" or table[root][1] != "hpeesofemx.exe":
        raise RuntimeError("Unknown ADS process tree")
    # hpeesofsim can be a sibling of DE, not a child.
    pending, seen, dds = [root], {root}, []
    while pending:
        parent = pending.pop()
        for child, (owner, exe) in table.items():
            if owner != parent or child in seen:
                continue
            if exe == "hpeesofdds.exe":
                dds.append(child)
            elif child != pid and exe not in {"eesofg2p.exe", "conhost.exe", "hpeesofprogress.exe"}:
                raise RuntimeError(f"Keep Main: active or unknown ADS child {exe} ({child})")
            seen.add(child)
            pending.append(child)
    return dds


def require_ready(session):
    if (session["ownership"] != "agent-owned" or not session.get("managed_session_id")
            or session["state"] != "workspace-ready" or session["reachable"] is not True
            or session["ui"].get("modal_blocking") is not False
            or session["ui"].get("application_ready") is not True):
        raise RuntimeError(f"Check ownership and readiness of {session['slot']}")


def close_previous(bridge, session):
    from ads_agent_bridge.bridge_client import request

    require_ready(session)
    slot, pid = session["slot"], session["ads_pid"]
    record = managed_record(slot)
    if (record["managed_session_id"] != session["managed_session_id"]
            or not bridge.same_path(record["workspace"], session["workspace"])):
        raise RuntimeError("Previous workspace or owner changed")

    inspected = inspect_designs(slot)
    if (inspected["pid"] != pid or not bridge.same_path(inspected["workspace"], session["workspace"])
            or any(flag != 0 for flag in inspected["designs"].values())):
        raise RuntimeError(f"Keep {slot}: unsaved edits or changed identity")
    current, = bridge.status(slot)["sessions"]
    require_ready(current)
    if (any(current[k] != session[k] for k in ("ads_pid", "managed_session_id", "workspace"))
            or current["ui"]["visible_window_count"] != 1 + len(inspected["designs"])):
        raise RuntimeError("ADS session changed or has additional windows")
    dds = idle_dds_pids(process_table(), pid)
    if dds:
        result = request("status", {}, slot, "dds")["result"]
        if (dds != [result["pid"]] or result["ui"]["modal_blocking"] is not False
                or result["ui"]["visible_window_count"] != 0):
            raise RuntimeError("Keep Main: open or unverified Data Display")
    result = bridge.shutdown(slot)
    if result.get("status") != "exited" or result.get("execution_error") or pid in process_table():
        raise RuntimeError(f"Exit unconfirmed for {slot}: {result.get('status')}. Check original session.")
    return {"slot": slot, "status": "exited", **inspected}


def ensure_main(bridge, workspace, instance, slot, previous_pid=0, separate_task=False):
    workspace = Path(workspace).resolve(strict=True)
    if not bridge.looks_like_workspace(workspace):
        raise ValueError("Invalid ADS workspace")
    slot = bridge.normalize_slot(slot)
    selected = bridge.select_instance(instance)
    if not selected.executable or not Path(selected.executable).is_file():
        raise ValueError("Missing ADS executable")
    instance = selected.instance_id
    table = process_table()
    live = []
    for s in bridge.status()["sessions"]:
        if s["state"] in {"absent", "orphaned"}:
            continue
        if (not s["reachable"] and s["ownership"] == "user-owned"
                and table.get(s["ads_pid"], (None, None))[1] != "hpeesofde.exe"):
            continue  # Old endpoint file, PID gone or recycled outside ADS.
        live.append(s)

    matches = [s for s in live if bridge.same_path(s.get("workspace"), workspace)]
    previous = next((s for s in live if s["slot"] == slot), None)
    target = None
    if matches:
        if previous in matches:
            target = previous
        elif len(matches) == 1:
            target = matches[0]
        else:
            raise RuntimeError("Multiple matching Mains. Select the verified owning slot.")
        require_ready(target)
        if managed_record(target["slot"])["instance_id"] != instance:
            raise RuntimeError("Workspace open in a different ADS installation")
    else:
        de_pids = {pid for pid, (_, name) in table.items() if name == "hpeesofde.exe"}
        if (de_pids - {s.get("ads_pid") for s in live}
                or any(not s["reachable"] or not s.get("workspace") for s in live)):
            raise RuntimeError("Identify the unverified or starting ADS Main before launching")
        if live and not previous and not separate_task:
            raise RuntimeError("Reuse the task's original slot and specify -PreviousPid to switch")
        if not os.environ.get("ADS_PRODSEL_PREVIOUS"):
            raise RuntimeError("ADS has no saved startup product")

    closed = None
    if previous and previous is not target:
        if not previous_pid or previous_pid != previous.get("ads_pid"):
            raise RuntimeError("Verify the previous task workspace and supply its -PreviousPid")
        closed = close_previous(bridge, previous)
    elif previous_pid and (not previous or previous_pid != previous.get("ads_pid")):
        raise RuntimeError("Previous PID no longer matches the slot")

    if target:
        # Read-only reuse. A disappearing endpoint must never trigger a launch.
        current, = bridge.status(target["slot"])["sessions"]
        require_ready(current)
        if any(current[k] != target[k] for k in ("ads_pid", "managed_session_id", "workspace")):
            raise RuntimeError("Target changed during reuse")
        return {"status": "ready", "launched": False, "reused": True,
                "slot": current["slot"], "session": current, "closed": closed,
                "workspace": str(workspace), "instance_id": instance}
    result = bridge.launch(instance, workspace, slot=slot)
    return {**result, "slot": slot, "closed": closed}


def main():
    import msvcrt
    from ads_agent_bridge import session_manager

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("workspace")
    parser.add_argument("instance")
    parser.add_argument("slot")
    parser.add_argument("--previous-pid", type=int, default=0)
    parser.add_argument("--separate-task", action="store_true")
    args = parser.parse_args()
    # Serialize discovery through verification across different slot names.
    lock = Path(os.environ["ADS_AGENT_HOME"]) / "ads-main.lock"
    with lock.open("a+b") as stream:
        stream.seek(0)
        msvcrt.locking(stream.fileno(), msvcrt.LK_NBLCK, 1)
        result = ensure_main(session_manager, **vars(args))
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0 if result["status"] == "ready" and not result.get("execution_error") else 1


if __name__ == "__main__":
    raise SystemExit(main())
