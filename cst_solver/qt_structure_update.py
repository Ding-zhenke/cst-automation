"""Explicit acknowledgement of the CST structure-update warning on reopen."""
import copy
import math
import re
import time

from .result_cache_dialog import _bridge, _identity

__all__ = ['inspect', 'acknowledge']
TITLE = 'CST MICROWAVE STUDIO 2026'
BODY = 'Inconsistent model information. Please perform a structure update before start editing.'


def _validate(snapshot):
    if not isinstance(snapshot, dict):
        raise ValueError('Complete UIA snapshot required')
    _identity(snapshot.get('pid'), snapshot.get('hwnd'), snapshot.get('creation_time'))
    stamp = snapshot.get('observed_at')
    body = snapshot.get('body')
    owner = snapshot.get('owner_hwnd')
    root = snapshot.get('root_id')
    if (snapshot.get('title') != TITLE or not isinstance(body, str) or ' '.join(body.split()) != BODY or
            snapshot.get('complete') is not True or snapshot.get('unsupported_controls') != [] or
            type(owner) is not int or owner <= 0 or owner == snapshot['hwnd'] or
            snapshot.get('owner_pid') != snapshot['pid'] or
            not isinstance(root, str) or not re.fullmatch(r'-?\d+(,-?\d+)+', root, flags=re.ASCII) or
            type(stamp) not in (int, float) or not math.isfinite(stamp) or not 0 <= time.time() - stamp <= 30):
        raise ValueError('Fresh exact owned CST structure-update warning required')
    controls = snapshot.get('controls')
    if not isinstance(controls, list) or len(controls) != 1 or not isinstance(controls[0], dict):
        raise ValueError('Exactly one OK button required')
    button = controls[0]
    button_id = button.get('id')
    if (button.get('kind') != 'ControlType.Button' or button.get('name') not in ('OK', 'Ok') or
            button.get('enabled') is not True or button.get('selected') is not None or
            not isinstance(button_id, str) or button_id == root or
            not re.fullmatch(r'-?\d+(,-?\d+)+', button_id, flags=re.ASCII)):
        raise ValueError('Exact enabled OK button required')


def inspect(*, pid, hwnd, expected_creation_time):
    """Read the exact warning with its current UIA button identity."""
    _identity(pid, hwnd, expected_creation_time)
    result = _bridge(dict(action='inspect_structure_update', pid=pid, hwnd=hwnd,
                          creation_time=expected_creation_time))
    observed = dict(result, observed_at=time.time())
    _validate(observed)
    return observed


def acknowledge(snapshot, *, authorization_note):
    """Invoke the warning's OK once, then let the original reopen call return."""
    observed = copy.deepcopy(snapshot)
    _validate(observed)
    if not isinstance(authorization_note, str) or not 0 < len(authorization_note.strip()) <= 2048:
        raise ValueError('Explicit acknowledgement authorization required')
    result = _bridge(dict(action='acknowledge_structure_update', pid=observed['pid'],
                          hwnd=observed['hwnd'], creation_time=observed['creation_time'],
                          snapshot=observed, authorization_note=authorization_note))
    return dict(result, before=observed, authorization_note=authorization_note,
                original_call_returned='unknown')
