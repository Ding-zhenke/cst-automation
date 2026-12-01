"""Build an isolated source copy to verify portable template wheel contents."""

from pathlib import Path
import shutil
import subprocess
import sys
from zipfile import ZipFile

import pytest

from cst_automation.process import hidden_console_flags


ROOT = Path(__file__).resolve().parents[1]


def test_wheel_contains_canonical_template_and_offline_preparer(tmp_path):
    pytest.importorskip("build")
    source = tmp_path / "source"
    source.mkdir()
    for name in ("pyproject.toml", "README.md", "LICENSE"):
        shutil.copyfile(ROOT / name, source / name)
    for name in ("cst_automation", "cst_solver", "tpc_service"):
        shutil.copytree(ROOT / name, source / name, ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
    # The complete build, egg-info and wheel stay in pytest's work/ temporary
    # tree. No final repository dist, global package install or network access.
    output = tmp_path / "wheel"
    completed = subprocess.run(
        [sys.executable, "-m", "build", "--wheel", "--no-isolation", "--outdir", str(output), str(source)],
        cwd=tmp_path, capture_output=True, text=True, encoding="utf-8", timeout=90,
        creationflags=hidden_console_flags(),
    )
    (tmp_path / "build.log").write_text(completed.stdout + completed.stderr, encoding="utf-8")
    assert completed.returncode == 0, completed.stdout + completed.stderr
    wheels = list(output.glob("*.whl"))
    assert len(wheels) == 1
    with ZipFile(wheels[0]) as wheel:
        names = set(wheel.namelist())
        for module in ("__init__.py", "prepare.py", "schematic_sp_audit.py"):
            path = Path("cst_automation/templates") / module
            assert wheel.read(path.as_posix()) == (ROOT / path).read_bytes()
        assert not any(name.startswith(("work/", "skills/", "tests/", "cst_mcp/")) for name in names)
