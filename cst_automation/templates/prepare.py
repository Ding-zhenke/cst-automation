"""Prepare standalone Python templates without loading the CST SDK."""

import hashlib
import json
from pathlib import Path

from ..result_templates import validate_python_result_template


def write_schematic_sp_audit_template(destination, *, settings):
    """Create a configured, standalone .py/.rtpy; never install or register it.

    ``settings`` contains output_directory (absolute), task_name (relative to
    Tasks), port_order, matrix_tree_paths (rows=output, columns=input), and the
    verified frequency_unit. The generated module needs only stdlib and CST.
    """
    from . import schematic_sp_audit

    schematic_sp_audit._checked_settings(settings)
    path = Path(destination).resolve()
    if path.suffix.lower() not in (".py", ".rtpy"):
        raise ValueError("Template destination must end in .py or .rtpy")
    configuration = json.dumps(settings, ensure_ascii=True, allow_nan=False, sort_keys=True)
    source = Path(schematic_sp_audit.__file__).read_text(encoding="utf-8")
    marker = 'DEFAULT_SETTINGS_JSON = "{}"'
    if source.count(marker) != 1:
        raise ValueError("Unexpected packaged template configuration marker")
    source = source.replace(marker, "DEFAULT_SETTINGS_JSON = " + repr(configuration))
    validation = validate_python_result_template(source)
    payload = source.encode("utf-8")
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("xb") as stream:
        stream.write(payload)
    return {
        "path": str(path),
        "sha256": hashlib.sha256(payload).hexdigest(),
        "validation": validation,
        "native_cst_binding_required": True,
        "native_binding_verified": False,
        "template_execution_verified": False,
        "parameter_association_verified": False,
    }
