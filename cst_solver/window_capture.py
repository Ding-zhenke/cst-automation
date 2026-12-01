"""One-shot, PID-scoped screenshots of the visible Windows desktop.

No CST SDK, UI Automation, window activation, or input is used. The image is
visual evidence only: overlapping windows can appear in the captured rectangle.
"""
import argparse
from contextlib import contextmanager
import ctypes
from ctypes import wintypes
from datetime import datetime, timezone
import hashlib
import io
import json
import os
from pathlib import Path

from .host import diagnose_host_session, process_identity

__all__ = ['list_windows', 'capture_window', 'WindowCaptureError']


class WindowCaptureError(RuntimeError):
    def __init__(self, code, message, **details):
        super().__init__(message)
        self.code, self.details = code, details


def _validate_identity(pid, expected_creation_time):
    if (type(pid) is not int or pid <= 0 or
            not isinstance(expected_creation_time, str) or
            not expected_creation_time.isdecimal() or int(expected_creation_time) <= 0):
        raise ValueError('Positive PID and exact decimal FILETIME creation_time required')


def _identity(pid, expected_creation_time):
    found = process_identity(pid)
    if found.get('status') != 'known' or found.get('creation_time') != expected_creation_time:
        raise WindowCaptureError('process_identity_changed', 'Process identity is unknown or changed',
                                 observed=found)
    return dict(pid=pid, creation_time=expected_creation_time)


def _check_desktop():
    report = diagnose_host_session()
    if report.get('desktop') != 'interactive':
        raise WindowCaptureError('desktop_unavailable', 'An accessible interactive desktop is required',
                                 desktop=report)


def _user32():
    if os.name != 'nt':
        raise WindowCaptureError('platform_unsupported', 'Window capture requires Windows')
    user = ctypes.WinDLL('user32', use_last_error=True)
    signatures = {
        'SetThreadDpiAwarenessContext': (ctypes.c_void_p, [ctypes.c_void_p]),
        'GetWindowRect': (wintypes.BOOL, [wintypes.HWND, ctypes.POINTER(wintypes.RECT)]),
        'IsWindowVisible': (wintypes.BOOL, [wintypes.HWND]),
        'IsIconic': (wintypes.BOOL, [wintypes.HWND]),
        'GetSystemMetrics': (ctypes.c_int, [ctypes.c_int]),
    }
    for name, (result, args) in signatures.items():
        getattr(user, name).restype, getattr(user, name).argtypes = result, args
    return user


@contextmanager
def _physical_pixels():
    user = _user32()
    previous = user.SetThreadDpiAwarenessContext(ctypes.c_void_p(-4))
    if not previous:
        raise WindowCaptureError('dpi_context_unavailable', 'Cannot select physical pixel coordinates')
    try:
        yield
    finally:
        if not user.SetThreadDpiAwarenessContext(previous):
            raise WindowCaptureError('dpi_context_restore_failed', 'Cannot restore thread DPI context')


def _enumerate_windows(pid):
    from .dialogs import list_windows as enumerate_windows
    return enumerate_windows(pid=pid)


def _geometry(hwnd):
    user, rect = _user32(), wintypes.RECT()
    if not user.GetWindowRect(hwnd, ctypes.byref(rect)):
        raise ctypes.WinError(ctypes.get_last_error())
    # WS_VISIBLE also holds for windows hidden on another virtual desktop.
    dwm = ctypes.WinDLL('dwmapi', use_last_error=True)
    dwm.DwmGetWindowAttribute.argtypes = [wintypes.HWND, wintypes.DWORD,
                                        ctypes.c_void_p, wintypes.DWORD]
    dwm.DwmGetWindowAttribute.restype = ctypes.c_long
    cloaked = wintypes.DWORD()
    result = dwm.DwmGetWindowAttribute(hwnd, 14, ctypes.byref(cloaked), ctypes.sizeof(cloaked))
    if result != 0:
        raise WindowCaptureError('window_visibility_unknown', 'Cannot read DWM window visibility',
                                 hresult=result)
    return dict(bounds=[rect.left, rect.top, rect.right, rect.bottom],
                visible=bool(user.IsWindowVisible(hwnd)), minimized=bool(user.IsIconic(hwnd)),
                cloaked=bool(cloaked.value))


def _virtual_bounds():
    user = _user32()
    left, top, width, height = [user.GetSystemMetrics(n) for n in (76, 77, 78, 79)]
    if width <= 0 or height <= 0:
        raise WindowCaptureError('desktop_bounds_unavailable', 'Virtual desktop has no usable bounds')
    return [left, top, left + width, top + height]


def _grab_image(bounds):
    try:
        from PIL import ImageGrab
    except ImportError as exc:
        raise WindowCaptureError('screenshot_dependency_missing',
                                 'Install cst-automation[screenshot] to capture images') from exc
    # Deliberately no window= argument: that route can use blocking PrintWindow.
    return ImageGrab.grab(bbox=tuple(bounds), all_screens=True)


def _window_record(window):
    return {key: window.get(key) for key in
            ('hwnd', 'pid', 'process', 'process_creation_time', 'title', 'class', 'owner', 'owner_pid')}


def _snapshot(pid, expected_creation_time, hwnd):
    _identity(pid, expected_creation_time)
    matches = [w for w in _enumerate_windows(pid) if w.get('hwnd') == hwnd and w.get('pid') == pid]
    if len(matches) != 1 or matches[0].get('process_creation_time') != expected_creation_time:
        raise WindowCaptureError('window_identity_changed', 'Target CST window is absent or its identity changed')
    result = _window_record(matches[0])
    result.update(_geometry(hwnd))
    _identity(pid, expected_creation_time)
    return result


def list_windows(*, pid, expected_creation_time):
    """List one known CST process's top-level windows without reading UIA trees.

    Creation time is the exact FILETIME string returned by host.process_identity;
    a session environment's integer ``started`` can be converted with ``str``.
    Bounds use physical pixels and include GetWindowRect's resize borders.
    """
    _validate_identity(pid, expected_creation_time)
    _check_desktop()
    with _physical_pixels():
        identity = _identity(pid, expected_creation_time)
        windows = []
        for window in _enumerate_windows(pid):
            if (window.get('pid') != pid or
                    window.get('process_creation_time') != expected_creation_time):
                raise WindowCaptureError('window_identity_changed', 'Window identity changed during enumeration')
            record = _window_record(window)
            record.update(_geometry(window['hwnd']))
            windows.append(record)
        _identity(pid, expected_creation_time)
    return dict(identity=identity, windows=windows, coordinate_space='physical_screen_pixels',
                observed_at=datetime.now(timezone.utc).isoformat(), read_only=True)


def _intersection(first, second):
    return [max(first[0], second[0]), max(first[1], second[1]),
            min(first[2], second[2]), min(first[3], second[3])]


def capture_window(output_path, *, pid, expected_creation_time, hwnd, max_size=1600, crop=None):
    """Capture current visible pixels inside one identified CST window as PNG.

    ``crop=(left, top, right, bottom)`` is relative to the full physical window
    bounds, before scaling; right/bottom are exclusive. ``max_size=0`` retains
    native pixels. Partly off-screen regions are clipped and recorded. Hidden,
    minimized or fully off-screen targets fail without changing the window.
    The absolute PNG path and its ``.json`` sidecar must not already exist.
    """
    _validate_identity(pid, expected_creation_time)
    if type(hwnd) is not int or hwnd <= 0:
        raise ValueError('Positive integer HWND required')
    if type(max_size) is not int or max_size < 0:
        raise ValueError('max_size must be a nonnegative integer')
    if not isinstance(output_path, (str, Path)) or not str(output_path).strip():
        raise ValueError('Absolute output PNG path required')
    path = Path(output_path)
    if not path.is_absolute() or path.suffix.lower() != '.png':
        raise ValueError('Absolute output PNG path required')
    receipt_path = path.with_suffix('.json')
    if path.exists() or receipt_path.exists():
        raise FileExistsError('PNG or JSON receipt already exists; choose a new output path')
    if crop is not None and (not isinstance(crop, (tuple, list)) or len(crop) != 4 or
                             any(type(v) is not int for v in crop)):
        raise ValueError('crop must contain four integer physical-pixel coordinates')
    _check_desktop()
    with _physical_pixels():
        before = _snapshot(pid, expected_creation_time, hwnd)
        if not before['visible'] or before['minimized'] or before.get('cloaked'):
            raise WindowCaptureError('window_not_visible', 'Target window is hidden, minimized or DWM-cloaked')
        bounds = before['bounds']
        width, height = bounds[2] - bounds[0], bounds[3] - bounds[1]
        if width <= 0 or height <= 0:
            raise WindowCaptureError('window_bounds_invalid', 'Target window has no usable bounds')
        relative = list(crop) if crop is not None else [0, 0, width, height]
        if not (0 <= relative[0] < relative[2] <= width and 0 <= relative[1] < relative[3] <= height):
            raise ValueError('crop must be a nonempty rectangle entirely inside the window')
        requested = [bounds[0] + relative[0], bounds[1] + relative[1],
                     bounds[0] + relative[2], bounds[1] + relative[3]]
        desktop = _virtual_bounds()
        captured = _intersection(requested, desktop)
        if captured[0] >= captured[2] or captured[1] >= captured[3]:
            raise WindowCaptureError('window_offscreen', 'Requested window region is outside the desktop')
        image = _grab_image(captured)
        after = _snapshot(pid, expected_creation_time, hwnd)
        _check_desktop()
        if before != after or desktop != _virtual_bounds():
            raise WindowCaptureError('window_changed_during_capture',
                                     'Window identity, bounds or desktop changed during capture; image discarded')
    original_size = [captured[2] - captured[0], captured[3] - captured[1]]
    if list(image.size) != original_size:
        raise WindowCaptureError('image_size_mismatch', 'Captured pixel size differs from requested bounds')
    image = image.convert('RGB')
    if max_size and max(image.size) > max_size:
        from PIL import Image
        image.thumbnail((max_size, max_size), Image.Resampling.LANCZOS)
    buffer = io.BytesIO()
    image.save(buffer, format='PNG')
    payload = buffer.getvalue()
    receipt = dict(path=str(path), receipt_path=str(receipt_path),
                   sha256=hashlib.sha256(payload).hexdigest(), bytes=len(payload),
                   identity=dict(pid=pid, creation_time=expected_creation_time), window=before,
                   captured_at=datetime.now(timezone.utc).isoformat(),
                   coordinate_space='physical_screen_pixels', bounds_source='GetWindowRect',
                   crop=relative, requested_bounds=requested, captured_bounds=captured,
                   virtual_desktop_bounds=desktop, clipped=captured != requested,
                   monitor_gap_coverage='not_verified',
                   original_size=original_size, image_size=list(image.size), max_size=max_size,
                   occlusion='unknown', evidence='visual_only', read_only=True,
                   native_settings_verified=False, solver_verified=False)
    path.parent.mkdir(parents=True, exist_ok=True)
    created = []
    try:
        with path.open('xb') as png:
            created.append(path)
            with receipt_path.open('x', encoding='utf-8') as sidecar:
                created.append(receipt_path)
                png.write(payload)
                json.dump(receipt, sidecar, ensure_ascii=False, indent=2)
                sidecar.write('\n')
    except Exception:
        for owned_path in reversed(created):
            owned_path.unlink(missing_ok=True)
        raise
    return receipt


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest='command', required=True)
    for name in ('list', 'capture'):
        command = commands.add_parser(name)
        command.add_argument('--pid', type=int, required=True)
        command.add_argument('--expected-creation-time', required=True, help='Exact decimal FILETIME string')
        if name == 'capture':
            command.add_argument('--hwnd', type=lambda value: int(value, 0), required=True)
            command.add_argument('--output', required=True)
            command.add_argument('--max-size', type=int, default=1600)
            command.add_argument('--crop', type=int, nargs=4, metavar=('LEFT', 'TOP', 'RIGHT', 'BOTTOM'))
    args = parser.parse_args(argv)
    try:
        common = dict(pid=args.pid, expected_creation_time=args.expected_creation_time)
        result = (list_windows(**common) if args.command == 'list' else
                  capture_window(args.output, **common, hwnd=args.hwnd, max_size=args.max_size, crop=args.crop))
        print(json.dumps(result, ensure_ascii=True, separators=(',', ':')))
        return 0
    except (WindowCaptureError, OSError, ValueError) as exc:
        print(json.dumps(dict(error=getattr(exc, 'code', type(exc).__name__), message=str(exc),
                              details=getattr(exc, 'details', {})), ensure_ascii=True, separators=(',', ':')))
        return 1


if __name__ == '__main__':
    raise SystemExit(main())
