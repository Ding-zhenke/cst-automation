"""Desktop admission tests without ADS or the optional Bridge packages."""

import importlib.util
from pathlib import Path
import sys
from types import SimpleNamespace
from unittest.mock import Mock

import pytest


ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "skills/keysight-ads-simulation/scripts/manage_ads_main.py"
SPEC = importlib.util.spec_from_file_location("manage_ads_main", SCRIPT)
main = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(main)


@pytest.fixture
def desktop(tmp_path, monkeypatch):
    old, new = (tmp_path / name / "同名_wrk" for name in ("old", "new"))
    for path in (old, new):
        path.mkdir(parents=True)
    s = dict(slot="task", ads_pid=7, state="workspace-ready", reachable=True,
             ownership="agent-owned", managed_session_id="owner", workspace=str(old),
             ui=dict(application_ready=True, modal_blocking=False, visible_window_count=2))
    table = {7: (6, "hpeesofde.exe"), 6: (1, "hpeesofemx.exe")}
    probe = dict(pid=7, workspace=str(old), designs={"lib:cell:schematic": 0})
    monkeypatch.setenv("ADS_PRODSEL_PREVIOUS", "saved")
    monkeypatch.setattr(main, "process_table", lambda: table)
    monkeypatch.setattr(main, "inspect_designs", lambda slot: probe)
    monkeypatch.setattr(main, "managed_record", lambda slot: dict(
        instance_id="ads", workspace=str(old), managed_session_id="owner"))
    monkeypatch.setitem(sys.modules, "ads_agent_bridge.bridge_client", SimpleNamespace(
        request=lambda *args: {"result": {"pid": 8, "ui": {"modal_blocking": False,
                                                           "visible_window_count": 1}}}))
    b = Mock()
    b.select_instance.return_value = SimpleNamespace(instance_id="ads", executable=SCRIPT)
    b.normalize_slot.side_effect = str.lower
    b.same_path.side_effect = lambda a, c: bool(a) and Path(a).resolve() == Path(c).resolve()
    b.status.return_value = {"sessions": [s]}
    b.shutdown.return_value = {"status": "cancelled"}
    b.launch.return_value = {"status": "ready"}
    return b, old, new, s, table, probe


def test_reuse_across_slots_without_relaunch(desktop):
    b, old, _, _, _, _ = desktop
    receipt = main.ensure_main(b, old / ".." / old.name, "ads", "retry")
    assert receipt["reused"] and receipt["slot"] == "task"
    b.launch.assert_not_called()
    b.shutdown.assert_not_called()


def test_same_basename_switch_waits_for_exit(desktop):
    b, _, new, _, table, _ = desktop

    def shutdown(slot):
        b.launch.assert_not_called()
        del table[7]
        return {"status": "exited"}

    b.shutdown.side_effect = shutdown
    result = main.ensure_main(b, new, "ads", "task", 7)
    assert result["closed"]["pid"] == 7
    b.launch.assert_called_once_with("ads", new, slot="task")


@pytest.mark.parametrize("risk", ["dirty", "solver", "dds", "modal", "unowned",
                                   "nonce", "pid", "starting", "unknown", "retry"])
def test_unsafe_switch_preserves_main(desktop, risk):
    b, _, new, s, table, probe = desktop
    if risk == "dirty":
        probe["designs"]["lib:cell:schematic"] = 1
    if risk in {"solver", "dds"}:
        table[8] = (6, "hpeesofsim.exe" if risk == "solver" else "hpeesofdds.exe")
    if risk == "modal":
        s["ui"]["modal_blocking"] = True
    if risk == "unowned":
        s["ownership"] = "user-owned"
    if risk == "nonce":
        s["managed_session_id"] = "changed"
    if risk == "starting":
        s.update(state="starting", reachable=False)
    if risk == "unknown":
        table[9] = (1, "hpeesofde.exe")
    with pytest.raises(RuntimeError):
        main.ensure_main(b, new, "ads", "retry" if risk == "retry" else "task",
                         8 if risk == "pid" else 7)
    b.shutdown.assert_not_called()
    b.launch.assert_not_called()


@pytest.mark.parametrize("status", ["cancelled", "exited"])
def test_no_launch_while_pid_still_live(desktop, status):
    b, _, new, *_ = desktop
    b.shutdown.return_value = {"status": status}
    with pytest.raises(RuntimeError, match="Exit unconfirmed"):
        main.ensure_main(b, new, "ads", "task", 7)
    b.launch.assert_not_called()


def test_independent_task_keeps_prior_main(desktop):
    b, _, new, *_ = desktop
    main.ensure_main(b, new, "ads", "other", separate_task=True)
    b.shutdown.assert_not_called()
    b.launch.assert_called_once()
