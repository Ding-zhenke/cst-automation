import json
from pathlib import Path
import subprocess
import sys

from cst_automation.process import hidden_console_flags


SCRIPT = Path(__file__).resolve().parents[1] / "skills/cst-sessions/scripts/compare_candidates.py"


def test_rebuild_comparison_from_artifacts_and_render_same_topology(tmp_path):
    paths = []
    for index in range(2):
        folder = tmp_path / str(index)
        folder.mkdir()
        (folder / "network.s2p").write_text("# GHz S RI R 50\n1 0 0 1 0 1 0 0 0\n")
        net = ('define Launch ( P Q )\nS2P:Block P Q 0 File="network.s2p"\n'
               + ('R:Filter P Q R=50 Ohm\n' if index == 0 else '')
               + 'end Launch\nLaunch:DUT in out\nPitch=0.9 mm opt{ 0.8 mm to 1 mm }\n')
        (folder / "model.net").write_text(net)
        (folder / "params.json").write_text('{"p":[{"name":"Pitch","v":900}]}')
        fields = {"pitch": {"kind": "parameter", "name": "Pitch", "unit": "um"} if index == 0 else
                  {"kind": "json", "path": "params.json", "pointer": "/p", "key": "name",
                   "row": "Pitch", "column": "v", "unit": "um"},
                  "filter": {"kind": "instance", "scope": "Launch", "name": "Filter",
                             "allow_absent": True},
                  "network": {"kind": "network", "scope": "Launch", "name": "Block"}}
        path = folder / "workflow.json"
        path.write_text(json.dumps({"identity": {"project_id": str(index)},
                                    "comparison": {"netlist": "model.net", "fields": fields}}))
        paths.append(path)

    def run(*extra, check=True):
        return subprocess.run([sys.executable, str(SCRIPT), *map(str, paths), *extra],
                              capture_output=True, text=True, check=check,
                              creationflags=hidden_console_flags())

    rows = json.loads(run().stdout)["fields"]
    assert rows["pitch"]["status"] == "same"
    assert rows["filter"]["candidate"]["value"] == {"present": False}
    assert rows["network"]["baseline"]["value"]["pins"] == ["P", "Q", "0"]
    assert rows["network"]["status"] == "same"
    preview = run("--format", "markdown").stdout
    assert 'filter (R)' in preview.split("### Candidate connections")[0]
    assert 'filter (R)' not in preview.split("### Candidate connections")[1]
    net = paths[1].parent / "model.net"
    net.write_text(net.read_text().replace('File="network.s2p"', 'File="network.s2p" InterpMode="linear"'))
    changed = json.loads(run().stdout)["fields"]["network"]
    assert changed["status"] == "changed"
    assert changed["candidate"]["value"]["attributes"] == 'InterpMode="linear"'
    (paths[1].parent / "network.s2p").unlink()
    assert run(check=False).returncode == 1
    path = paths[0].parent / "model.net"
    path.write_text(path.read_text().replace("Launch:DUT in out", "; removed"))
    unresolved = json.loads(run(check=False).stdout)["fields"]["filter"]["baseline"]
    assert "no verified top-level instance" in unresolved["unresolved"]
