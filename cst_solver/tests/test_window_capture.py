"""Read-only screenshot boundaries; desktop and pixels are fake unless noted."""
from contextlib import nullcontext
import json

import pytest

from cst_solver import window_capture as capture


IDENTITY = dict(pid=123, expected_creation_time='134000000000000000')


@pytest.fixture
def desktop(monkeypatch):
    state = {
        'hwnd': 456, 'pid': 123, 'process': 'cstd.exe',
        'process_creation_time': IDENTITY['expected_creation_time'],
        'title': 'Example - CST', 'class': 'QtQWindowIcon',
        'visible': True, 'minimized': False, 'cloaked': False, 'bounds': [-100, 0, 1900, 1000],
    }
    monkeypatch.setattr(capture, '_check_desktop', lambda: None)
    monkeypatch.setattr(capture, '_physical_pixels', nullcontext)
    monkeypatch.setattr(capture, 'process_identity', lambda pid: {
        'pid': pid, 'status': 'known', 'creation_time': IDENTITY['expected_creation_time'],
    })
    monkeypatch.setattr(capture, '_enumerate_windows', lambda pid: [dict(state)])
    monkeypatch.setattr(capture, '_geometry', lambda hwnd: {
        'bounds': list(state['bounds']), 'visible': state['visible'],
        'minimized': state['minimized'], 'cloaked': state['cloaked'],
    })
    monkeypatch.setattr(capture, '_virtual_bounds', lambda: [-1920, 0, 1920, 1080])
    return state


@pytest.mark.parametrize('changed', [
    {'pid': True}, {'pid': 0}, {'expected_creation_time': 134000000000000000},
    {'expected_creation_time': '1793753946.5827365'}, {'expected_creation_time': ''},
])
def test_invalid_identity_rejected_before_desktop(monkeypatch, changed):
    monkeypatch.setattr(capture, '_check_desktop', lambda: pytest.fail('desktop accessed'))
    with pytest.raises((ValueError, TypeError)):
        capture.list_windows(**dict(IDENTITY, **changed))


def test_changed_process_refused(desktop, monkeypatch, tmp_path):
    monkeypatch.setattr(capture, 'process_identity', lambda pid: {
        'pid': pid, 'status': 'known', 'creation_time': '999',
    })
    monkeypatch.setattr(capture, '_grab_image', lambda bbox: pytest.fail('pixels read'))
    with pytest.raises((ValueError, RuntimeError)):
        capture.capture_window(tmp_path / 'changed.png', hwnd=456, **IDENTITY)
    assert not list(tmp_path.iterdir())


@pytest.mark.parametrize('changed', [
    {'visible': False}, {'minimized': True}, {'cloaked': True}, {'pid': 999},
    {'bounds': [3000, 0, 3200, 300]},
])
def test_unavailable_window_refused_without_capture(desktop, monkeypatch, tmp_path, changed):
    desktop.update(changed)
    monkeypatch.setattr(capture, '_grab_image', lambda bbox: pytest.fail('pixels read'))
    with pytest.raises((ValueError, RuntimeError)):
        capture.capture_window(tmp_path / 'unavailable.png', hwnd=456, **IDENTITY)
    assert not list(tmp_path.iterdir())


@pytest.mark.parametrize('options', [
    {'hwnd': True}, {'max_size': -1}, {'max_size': True},
    {'crop': [100, 10, 50, 20]}, {'crop': [-1, 0, 100, 100]},
    {'crop': [0, 0, 3000, 100]}, {'crop': [0, 0, 1.5, 10]},
])
def test_invalid_capture_options_do_not_read_pixels(desktop, monkeypatch, tmp_path, options):
    monkeypatch.setattr(capture, '_grab_image', lambda bbox: pytest.fail('pixels read'))
    with pytest.raises((ValueError, TypeError)):
        capture.capture_window(tmp_path / 'invalid.png', **{**IDENTITY, 'hwnd': 456, **options})


def image_backend(monkeypatch):
    image = pytest.importorskip('PIL.Image')
    grabbed = []

    def grab(bounds):
        grabbed.append(list(bounds))
        return image.new('RGB', (bounds[2] - bounds[0], bounds[3] - bounds[1]), '#2468ac')

    monkeypatch.setattr(capture, '_grab_image', grab)
    return image, grabbed


def test_png_receipt_and_default_size(desktop, monkeypatch, tmp_path):
    image, grabbed = image_backend(monkeypatch)
    output = tmp_path / 'view.png'
    receipt = capture.capture_window(output, hwnd=456, **IDENTITY)
    assert grabbed == [[-100, 0, 1900, 1000]]
    with image.open(output) as actual:
        assert actual.size == (1600, 800)
        assert actual.getpixel((0, 0)) == (36, 104, 172)
    import hashlib
    assert receipt['sha256'] == hashlib.sha256(output.read_bytes()).hexdigest()
    assert receipt['occlusion'] == 'unknown'
    stored = json.loads(next(tmp_path.glob('*.json')).read_text(encoding='utf-8'))
    assert stored == receipt
    assert 'base64' not in receipt


def test_crop_uses_window_pixels_before_scaling(desktop, monkeypatch, tmp_path):
    image, grabbed = image_backend(monkeypatch)
    output = tmp_path / 'crop.png'
    capture.capture_window(output, hwnd=456, crop=(100, 50, 600, 450), max_size=0, **IDENTITY)
    assert grabbed == [[0, 50, 500, 450]]
    with image.open(output) as actual:
        assert actual.size == (500, 400)


def test_partial_offscreen_capture_reports_clipping(desktop, monkeypatch, tmp_path):
    _, grabbed = image_backend(monkeypatch)
    desktop['bounds'] = [-2000, 0, -1000, 600]
    receipt = capture.capture_window(tmp_path / 'partial.png', hwnd=456, **IDENTITY)
    assert grabbed == [[-1920, 0, -1000, 600]]
    assert receipt['clipped'] is True


def test_window_moved_during_capture_leaves_no_artifacts(desktop, monkeypatch, tmp_path):
    image = pytest.importorskip('PIL.Image')

    def moving(bounds):
        desktop['bounds'][0] += 1
        return image.new('RGB', (2000, 1000))

    monkeypatch.setattr(capture, '_grab_image', moving)
    with pytest.raises((ValueError, RuntimeError)):
        capture.capture_window(tmp_path / 'moving.png', hwnd=456, **IDENTITY)
    assert not list(tmp_path.iterdir())


def test_existing_output_is_preserved(desktop, monkeypatch, tmp_path):
    output = tmp_path / 'existing.png'
    output.write_bytes(b'keep existing evidence')
    monkeypatch.setattr(capture, '_grab_image', lambda bbox: pytest.fail('pixels read'))
    with pytest.raises(FileExistsError):
        capture.capture_window(output, hwnd=456, **IDENTITY)
    assert output.read_bytes() == b'keep existing evidence'


def test_existing_receipt_is_preserved(desktop, monkeypatch, tmp_path):
    output = tmp_path / 'existing.png'
    output.with_suffix('.json').write_text('keep receipt', encoding='utf-8')
    monkeypatch.setattr(capture, '_grab_image', lambda bbox: pytest.fail('pixels read'))
    with pytest.raises(FileExistsError):
        capture.capture_window(output, hwnd=456, **IDENTITY)
    assert not output.exists()
    assert output.with_suffix('.json').read_text(encoding='utf-8') == 'keep receipt'


def test_process_exits_during_capture_discards_image(desktop, monkeypatch, tmp_path):
    image = pytest.importorskip('PIL.Image')

    def exited(bounds):
        monkeypatch.setattr(capture, 'process_identity', lambda pid: {'status': 'unknown'})
        return image.new('RGB', (2000, 1000))

    monkeypatch.setattr(capture, '_grab_image', exited)
    with pytest.raises(capture.WindowCaptureError, match='identity'):
        capture.capture_window(tmp_path / 'exited.png', hwnd=456, **IDENTITY)
    assert not list(tmp_path.iterdir())


def test_backend_size_mismatch_rejected(desktop, monkeypatch, tmp_path):
    image = pytest.importorskip('PIL.Image')
    monkeypatch.setattr(capture, '_grab_image', lambda bounds: image.new('RGB', (10, 10)))
    with pytest.raises(capture.WindowCaptureError) as exc:
        capture.capture_window(tmp_path / 'mismatch.png', hwnd=456, **IDENTITY)
    assert exc.value.code == 'image_size_mismatch'
    assert not list(tmp_path.iterdir())


def test_dpi_context_restored_after_error(monkeypatch):
    calls = []

    class User:
        def SetThreadDpiAwarenessContext(self, context):
            calls.append(context)
            return 1234

    monkeypatch.setattr(capture, '_user32', User)
    with pytest.raises(ValueError, match='capture failed'):
        with capture._physical_pixels():
            raise ValueError('capture failed')
    assert len(calls) == 2
    assert calls[-1] == 1234


def test_grab_uses_screen_rectangle_not_printwindow(monkeypatch):
    grab = pytest.importorskip('PIL.ImageGrab')
    calls = []
    monkeypatch.setattr(grab, 'grab', lambda **kwargs: calls.append(kwargs) or 'pixels')
    assert capture._grab_image([-100, 10, 900, 600]) == 'pixels'
    assert calls == [{'bbox': (-100, 10, 900, 600), 'all_screens': True}]


def test_cli_failure_is_compact_json_without_traceback(desktop, capsys):
    assert capture.main(['capture', '--pid', '123', '--expected-creation-time',
                         IDENTITY['expected_creation_time'], '--hwnd', '456',
                         '--output', 'relative.png']) == 1
    stdout = capsys.readouterr()
    assert json.loads(stdout.out)['error'] == 'ValueError'
    assert stdout.err == ''


def test_list_contains_metadata_only(desktop):
    result = capture.list_windows(**IDENTITY)
    assert result['windows'][0]['hwnd'] == 456
    assert result['windows'][0]['bounds'] == [-100, 0, 1900, 1000]
    assert not {'body', 'buttons', 'controls', 'children'} & result['windows'][0].keys()
