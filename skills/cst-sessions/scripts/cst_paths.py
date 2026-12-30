"""Path guard for direct CST SDK use on Windows. No SDK import or drive changes."""
from pathlib import Path
import os


def sdk_path(target, alias=None):
    """Check an existing project or a new save target. Preserve the ASCII spelling."""
    real = Path(target).absolute()
    view = Path(alias).absolute() if alias is not None else real
    if not str(view).isascii() or view.name != real.name or view.suffix.lower() != ".cst":
        raise ValueError("Use an ASCII CST path with an unchanged ASCII filename")
    if not real.parent.samefile(view.parent):
        raise ValueError("CST alias points to a different directory")
    if real.is_symlink() or view.is_symlink():
        raise ValueError("Use a direct CST file, not a file symlink")
    if real.exists() and (not real.is_file() or not real.samefile(view)):
        raise ValueError("CST file identity mismatch")
    return str(view)


def verify_project(env, project, target, alias=None):
    """Check both SDK views before editing and before/after saving."""
    view = sdk_path(target, alias)
    if not Path(target).is_file():
        raise FileNotFoundError(target)
    def key(path):
        return os.path.normcase(os.path.normpath(os.fspath(path)))
    current = project.filename()
    opened = env.list_open_projects()
    if key(current) != key(view) or sum(key(p) == key(view) for p in opened) != 1:
        raise RuntimeError("CST project path changed or missing in DesignEnvironment")
    if not os.path.samefile(current, target):
        raise RuntimeError("CST project identity changed")


def save_checked(env, project, target, alias=None):
    """Guard an existing project. Check model-specific contents separately."""
    verify_project(env, project, target, alias)
    result = project.save()
    if result is False:
        raise RuntimeError("CST save failed")
    verify_project(env, project, target, alias)
    return result
