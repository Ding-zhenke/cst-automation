"""Offline UU integration, without importing a UU client or ADS."""
import importlib.util
import json
from pathlib import Path
import shutil
from types import SimpleNamespace
from zipfile import ZipFile

import pytest

from cst_automation import ads_batch as batch


scripts = Path(__file__).resolve().parents[1] / "skills/keysight-ads-simulation/scripts"
spec = importlib.util.spec_from_file_location("ads_uu", scripts / "ads_uu.py")
uu = importlib.util.module_from_spec(spec)
spec.loader.exec_module(uu)


@pytest.fixture
def plan(tmp_path):
    (tmp_path / "model.net").write_text("SP:SP1")
    (tmp_path / "excluded.key").write_text("private")
    path = tmp_path / "plan.json"
    batch._save(path, {"resources": {k: {"device": "mock_" + k, "folder": r"D:\Jobs"}
                                     for k in ("east", "west")},
                       "cases": [{"id": k, "netlist": "model.net"} for k in ("A", "B", "C")]})
    return path


def simulate(**kwargs):
    out = kwargs["output_dir"]
    out.mkdir(parents=True)
    name = kwargs["dataset_name"]
    shutil.copyfile(kwargs["netlist"], out / (name + ".net"))
    (out / (name + ".ds")).write_bytes(b"synthetic")
    (out / (name + ".ckt.out")).write_text("ok")
    batch._save(out / "status.json", {"status": "ok", "return_code": 0, "fatal_errors": [],
                                      "metrics": {"simulator": {"return_code": 0},
                                                  "dataset_inventory": {"rows": 1}}})


class MockLink:
    def __init__(self, root):
        self.root = root
        self.calls = []
        self.busy = False

    def doctor(self):
        self.calls.append("doctor")

    def resolve(self, name):
        return name

    def transfer(self, op, device, source, dest, report):
        self.calls.append(op)
        if op == "push":
            shutil.copytree(source, self.root / device)
        else:
            assert source.name == "result"
            shutil.copytree(self.root / device / "result", dest / "result")
        report.update(verified=True)

    def control(self, item, job, start, report):
        root = self.root / item["device_id"]
        if not start:
            self.calls.append("status")
            return "running" if self.busy else "ready"
        self.calls.append("start")
        packet = root / "payload.zip"
        assert batch._digest(packet) == item["sha256"]
        with ZipFile(packet) as z:
            assert "excluded.key" not in z.namelist()
            assert set(uu.WORKER_FILES).issubset(z.namelist())
            assert b"mock_" not in z.read("job.json")
            z.extractall(root / "worker")
        config = batch._json(root / "worker/job.json")
        assert config["batch"] == job
        queue = root / "worker/q"
        batch.execute(queue, config["resource"], job, config["sha256"], root / "w", simulate)
        shutil.copytree(queue / job / config["resource"] / "result", root / "result")
        batch._save(root / "result/node.json", {"phase": "complete", "code": 0})
        return "running"


def test_automatic_uu_fanout_and_collection(plan):
    link = MockLink(plan.parent)
    run = plan.parent / "run"
    report = uu.coordinate(run, link, plan=plan)
    assert link.calls == ["doctor", "push", "start", "push", "start", "status", "pull", "status", "pull"]
    assert [r["state"] for r in report["resources"].values()] == ["collected"] * 2
    assert len(list((run / "results").rglob("*.ds"))) == 3
    assert uu.coordinate(run, link) == report
    assert len(link.calls) == 9
    with pytest.raises(FileExistsError):
        uu.coordinate(run, link, plan=plan)


def test_timeout_resumes_without_resending_or_relaunching(plan):
    link = MockLink(plan.parent)
    run = plan.parent / "run"
    link.busy = True
    report = uu.coordinate(run, link, plan=plan, wait=0)
    assert {v["uu_state"] for v in report["resources"].values()} == {"running"}
    link.busy = False
    report = uu.coordinate(run, link)
    assert {v["state"] for v in report["resources"].values()} == {"collected"}
    assert link.calls.count("push") == link.calls.count("start") == 2


def test_uncertain_launch_only_probes_on_resume(plan):
    class Interrupted(MockLink):
        def control(self, item, job, start, report):
            result = super().control(item, job, start, report)
            if start:
                raise TimeoutError("no ack")
            return result

    link = Interrupted(plan.parent)
    run = plan.parent / "run"
    with pytest.raises(TimeoutError):
        uu.coordinate(run, link, plan=plan)
    report = uu.coordinate(run, link)
    assert report["resources"]["east"]["state"] == "collected"
    assert report["resources"]["west"]["state"] == "error"
    assert link.calls.count("start") == 1


def test_invalid_duplicate_target_before_push(plan):
    link = MockLink(plan.parent)
    link.resolve = lambda name: "same"
    with pytest.raises(ValueError, match="one resource"):
        uu.coordinate(plan.parent / "run", link, plan=plan)
    assert link.calls == ["doctor"]


@pytest.mark.parametrize("folder", [r"\\share\folder", "D:\\a';exit", r"D:\a\..\b", "D:\\a\nb", "relative"])
def test_reject_invalid_folder_before_any_uu_calls(plan, folder):
    config = batch._json(plan)
    config["resources"]["west"]["folder"] = folder
    batch._save(plan, config)
    link = MockLink(plan.parent)
    with pytest.raises(ValueError):
        uu.coordinate(plan.parent / "run", link, plan=plan)
    assert not link.calls


def test_preflight_failure_is_returned(plan):
    class NoLicense(MockLink):
        def control(self, item, job, start, report):
            folder = self.root / item["device_id"] / "result"
            folder.mkdir()
            batch._save(folder / "node.json", {"phase": "preflight", "code": 1})
            (folder / "preflight.log").write_text("test failure")
            return "ready"
    run = plan.parent / "run"
    report = uu.coordinate(run, NoLicense(plan.parent), plan=plan)
    assert all(i["state"] == "error" and i["node"]["phase"] == "preflight"
               for i in report["resources"].values())
    assert len(list(run.rglob("preflight.log"))) == 2


def test_status_only_has_no_launch_command():
    lines = []
    peer = SimpleNamespace(line=lines.append, wait=lambda *a, **k: [None, "ready"])
    args = (peer, {"folder": r"D:\Jobs"}, "a"*32, "b"*64)
    uu._remote_command(*args, False)
    assert "Start-Process" not in "".join(lines)
    lines.clear()
    uu._remote_command(*args, True)
    text = "\n".join(lines)
    assert text.index("ComputeHash") < text.index("ExtractToDirectory") < text.index("Start-Process")
    assert "run_uu_node.ps1" in text and "-WindowStyle Hidden" in text


@pytest.mark.parametrize("override", [{"stage": "transport"}, {"terminal_release": "unconfirmed"},
                                      {"panel_release": "unconfirmed"}, {"receipt": {"verified": False}},
                                      {"disconnected": False}, {"peer_monitor_closed": False},
                                      {"panel": {"uuActivationEvents": 1}}])
def test_transfer_checks_receipts_before_advancing(override):
    link = uu.UU.__new__(uu.UU)
    link.peer = True
    def invoke(report, *args):
        assert "--check-peer" in args and "--native-background" in args
        report.update(transport="uu-native-background", stage="verified", receipt={"verified": True},
                      disconnected=True, terminal_release="closed", panel_release="closed",
                      peer_route={"samples": 3}, peer_monitor_closed=True)
        report.update(override)
    link._invoke = invoke
    with pytest.raises(RuntimeError):
        link.transfer("push", "test", "in", "out", {})
