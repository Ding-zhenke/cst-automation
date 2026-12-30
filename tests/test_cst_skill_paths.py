"""Regression checks for Windows CST SDK path handling, without launching CST."""
import importlib.util
from pathlib import Path
from unittest.mock import Mock

import pytest

SCRIPT = Path(__file__).resolve().parents[1] / "skills/cst-sessions/scripts/cst_paths.py"
spec = importlib.util.spec_from_file_location("cst_paths", SCRIPT)
guard = importlib.util.module_from_spec(spec)
spec.loader.exec_module(guard)


def test_reject_unicode_before_sdk(tmp_path):
    folder = tmp_path / "工程"
    folder.mkdir()
    with pytest.raises(ValueError, match="ASCII"):
        guard.sdk_path(folder / "board.cst")
    with pytest.raises(ValueError, match="ASCII"):
        guard.sdk_path(tmp_path / "电路.cst", tmp_path / "board.cst")


def test_validate_mapping_and_preserve_alias(tmp_path, monkeypatch):
    real = tmp_path / "工程"
    real.mkdir()
    target = real / "board.cst"
    target.touch()
    view = tmp_path / "ascii" / "board.cst"
    view.parent.mkdir()
    view.touch()
    with pytest.raises(ValueError):
        guard.sdk_path(target, view)
    if not str(tmp_path).isascii():
        pytest.skip("Alias fixture needs an ASCII path")
    original = Path.samefile
    def mapped(path, other):
        if (path, other) in [(real, view.parent), (target, view)]:
            return True
        return original(path, other)
    monkeypatch.setattr(Path, "samefile", mapped)
    assert guard.sdk_path(target, view) == str(view)


def test_check_both_views_before_and_after_save(tmp_path):
    if not str(tmp_path).isascii():
        pytest.skip("SDK fixture needs an ASCII path")
    file = tmp_path / "board.cst"
    file.touch()
    env, project = Mock(), Mock()
    project.filename.return_value = str(file)
    wrong = str(tmp_path / "错位" / file.name)
    env.list_open_projects.return_value = [wrong]
    with pytest.raises(RuntimeError):
        guard.save_checked(env, project, file)
    project.save.assert_not_called()
    env.list_open_projects.side_effect = [[str(file)], [wrong]]
    with pytest.raises(RuntimeError):
        guard.save_checked(env, project, file)
    project.save.assert_called_once()
    env.list_open_projects.side_effect = None
    env.list_open_projects.return_value = [str(file)]
    guard.save_checked(env, project, file)
    assert project.save.call_count == 2
