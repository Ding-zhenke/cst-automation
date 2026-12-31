"""Offline ADS exchange checks with no solver or network access."""

import hashlib
import importlib
import json
from pathlib import Path
import shutil
import sys
from types import SimpleNamespace
from zipfile import ZipFile

import pytest

from cst_automation import ads_batch as batch


@pytest.fixture
def plan(tmp_path):
    for n in ("east", "west"):
        (tmp_path / n).mkdir()
    (tmp_path / "原始数据.s2p").write_bytes(b"synthetic SNP")
    (tmp_path / "private.key").write_text("excluded")
    (tmp_path / "input.net").write_text('S2P:X N1 N2 File="fixture.s2p"')
    path = tmp_path / "plan.json"
    path.write_text(json.dumps({
        "resources": {"east": "east", "west": "west"},
        "cases": [{"id": key, "netlist": "input.net", "block": "SP1.SP",
                   "files": {"fixture.s2p": "原始数据.s2p"}}
                  for key in ("A", "B", "C")]
    }), encoding="utf-8")
    return path


@pytest.fixture
def runner():
    calls = []

    def run(**kwargs):
        key = kwargs["dataset_name"]
        calls.append(key)
        assert kwargs["block"] == "SP1.SP"
        folder = kwargs["output_dir"]
        folder.mkdir(parents=True)
        text = kwargs["netlist"].read_text()
        assert (folder / text.split('"')[1]).read_bytes() == b"synthetic SNP"
        (folder / f"{key}.net").write_text(text)
        (folder / f"{key}.ckt.out").write_text("simulated log")
        if key == "B":
            raise RuntimeError("simulated license failure")
        (folder / f"{key}.ds").write_bytes(b"synthetic dataset")
        (folder / "extra.tmp").write_bytes(b"not exported")
        (folder / "status.json").write_text(json.dumps({
            "status": "ok", "return_code": 0, "fatal_errors": [],
            "metrics": {"simulator": {"return_code": 0}, "dataset_inventory": {"rows": 1}}
        }))

    run.calls = calls
    return run


def launch(run, node, runner, scratch="local", sha=None):
    report = json.loads((run / "batch.json").read_text())
    info = report["resources"][node]
    return batch.execute(info["queue"], node, report["batch"], sha or info["sha256"],
                         run.parent / scratch, runner)


def test_split_dedupe_partial_return_failed_node_and_replay(plan, runner):
    run = plan.parent / "run"
    report = batch.dispatch(plan, run)
    assert list(report["resources"]["east"]["cases"]) == ["A", "C"]
    with ZipFile(run / "east.zip") as packet:
        assert len(packet.namelist()) == 4
        assert len([n for n in packet.namelist() if n.startswith("inputs/")]) == 1
        assert "private.key" not in packet.namelist()
    assert batch.publish(run) == report
    assert batch.main(["collect", str(run)]) == 1
    with pytest.raises(ValueError, match="SHA-256"):
        launch(run, "east", runner, sha="0" * 64)
    assert not runner.calls
    done = launch(run, "east", runner)
    assert launch(run, "east", runner) == done
    with pytest.raises(FileExistsError, match="claimed"):
        launch(run, "east", runner, scratch="other")
    nodes = batch.collect(run)["resources"]
    assert nodes["east"]["state"] == "collected"
    assert nodes["west"]["state"] == "pending"
    assert not list(run.rglob("extra.tmp"))
    assert launch(run, "west", runner)["failed"] == ["B"]
    assert batch.main(["collect", str(run)]) == 2
    out = run / "results"
    assert "license failure" in (out / "west/B/status.json").read_text()
    assert (out / "west/B/B.ckt.out").is_file()
    assert runner.calls == ["A", "C", "B"]
    (out / "east/A/A.ds").write_bytes(b"changed")
    assert batch.collect(run)["resources"]["east"]["state"] == "error"


@pytest.mark.parametrize("field,value", [
    ("resource", "unknown"), ("id", "a"), ("id", "../escape"), ("id", "COM1"),
    ("files", {}), ("files", {"absent.s2p": "x"}), ("typo", 1),
])
def test_entire_plan_validated_before_send(plan, runner, field, value):
    data = json.loads(plan.read_text())
    data["cases"][-1][field] = value
    plan.write_text(json.dumps(data))
    with pytest.raises(ValueError):
        batch.dispatch(plan, plan.parent / "run")
    assert not list((plan.parent / "east").iterdir())


def test_recover_from_return_interruption_without_resolve(plan, runner, monkeypatch):
    run = plan.parent / "run"
    report = batch.dispatch(plan, run)
    with monkeypatch.context() as patch:
        def offline(*args):
            raise OSError("offline")

        patch.setattr(batch, "_publish", offline)
        with pytest.raises(OSError, match="offline"):
            launch(run, "east", runner)
    assert batch.collect(run)["resources"]["east"]["state"] == "claimed"
    launch(run, "east", runner)
    assert runner.calls == ["A", "C"]
    folder = plan.parent / "east" / report["batch"] / "east/result"
    packet = folder / "packet.zip"
    with ZipFile(packet, "a") as z:
        z.writestr("../unexpected", "bad")
    info = batch.collect(run)["resources"]["east"]
    assert "checksum" in info["error"]
    (folder / "receipt.json").write_text(json.dumps({
        "sha256": hashlib.sha256(packet.read_bytes()).hexdigest()}))
    assert "Invalid archive member" in batch.collect(run)["resources"]["east"]["error"]
    assert not (run / "results/east").exists()


def test_pinned_assignment_and_foreign_result(plan, runner):
    data = json.loads(plan.read_text())
    for case in data["cases"]:
        case["resource"] = "east"
    plan.write_text(json.dumps(data))
    run = plan.parent / "run"
    first = batch.dispatch(plan, run)
    assert list(first["resources"]) == ["east"]
    launch(run, "east", runner)
    assert runner.calls == ["A", "B", "C"]
    other = plan.parent / "other"
    second = batch.dispatch(plan, other)
    queue = plan.parent / "east"
    shutil.copytree(queue / first["batch"] / "east/result",
                    queue / second["batch"] / "east/result")
    assert "identity" in batch.collect(other)["resources"]["east"]["error"]
    assert batch.collect(run)["resources"]["east"]["state"] == "failed"


@pytest.mark.parametrize("file,content", [("A.net", b"different"), ("A.ds", b"")])
def test_reject_inconsistent_success(plan, runner, file, content):
    def wrong_output(**kwargs):
        runner(**kwargs)
        if kwargs["dataset_name"] == "A":
            (kwargs["output_dir"] / file).write_bytes(content)

    run = plan.parent / "run"
    batch.dispatch(plan, run)
    launch(run, "east", wrong_output)
    assert batch.collect(run)["resources"]["east"]["state"] == "error"
    assert not (run / "results/east").exists()


def test_wait_skips_already_verified_files(plan, runner, monkeypatch):
    run = plan.parent / "run"
    batch.dispatch(plan, run)
    launch(run, "east", runner)
    checks = []
    original = batch._check_result

    def check(*args):
        checks.append(args[2])
        return original(*args)

    monkeypatch.setattr(batch, "_check_result", check)
    monkeypatch.setattr(batch.time, "sleep", lambda _: launch(run, "west", runner))
    report = batch.collect(run, wait=10)
    assert report["resources"]["west"]["state"] == "failed"
    assert checks == ["east", "west"]


def test_real_skill_entry_with_stubbed_simulator_and_dataset(plan, monkeypatch):
    scripts = Path(__file__).resolve().parents[1] / "skills/keysight-ads-simulation/scripts"
    monkeypatch.syspath_prepend(str(scripts))
    worker = importlib.import_module("run_ads_batch")
    single = importlib.import_module("run_circuit_simulation")

    class Simulator:
        def run_netlist(self, text, **kw):
            directory = Path(kw["working_dir"])
            assert directory == Path(kw["output_dir"])
            assert (directory / text.split('"')[1]).read_bytes() == b"synthetic SNP"
            Path(kw["output_file"]).write_text("simulated log")
            Path(kw["netlist_file"]).write_text(text)
            (directory / (kw["dataset_name"] + ".ds")).write_bytes(b"synthetic")
            return 0

    monkeypatch.setitem(sys.modules, "keysight.edatoolbox", SimpleNamespace(
        ads=SimpleNamespace(CircuitSimulator=Simulator)))
    monkeypatch.setattr(single, "_inventory_dataset", lambda *a: {"rows": 1})
    run = plan.parent / "run"
    report = batch.dispatch(plan, run)
    for node, info in report["resources"].items():
        assert worker.main(["--queue", info["queue"], "--resource", node,
                            "--batch", report["batch"], "--sha256", info["sha256"],
                            "--scratch", str(plan.parent / "local")]) == 0
    assert batch.main(["collect", str(run), "--wait", "2"]) == 0
    assert (run / "results/east/A/A_simulator_input.net").exists()
