"""Source hints must be useful after an edit, without executing the generator."""
import hashlib
import json

import pytest

from tpc_service.sessions.task_source import capture_source, source_location


PLAN = dict(stages=[
    dict(calls=[dict(method='set_units')]),
    dict(calls=[dict(method='create_brick'), dict(method='subtract')]),
])
FAILURE = dict(stage='model_api.calls[1].subtract')


def test_retained_location_after_source_edit(tmp_path):
    path = tmp_path / '建模.py'
    raw = (
        "raise RuntimeError('must never import')\n"
        "def other(): return dict(method='subtract')\n"
        "def generate():\n"
        "    label = '配套文件'\n"
        "    return [dict(method='create_brick'),\n"
        "            {'method': 'subtract', 'args': ['part', 'tool']}]\n"
    ).encode('utf-8-sig')
    path.write_bytes(raw)
    source = capture_source(path, 'generate', PLAN)
    serialized = json.dumps(source, ensure_ascii=False, sort_keys=True)
    assert '配套文件' not in serialized and 'part' not in serialized
    assert source['sha256'] == hashlib.sha256(raw).hexdigest()
    path.write_text('def generate(): pass')
    assert capture_source(path, 'generate', PLAN)['sha256'] != source['sha256']
    hint = source_location(json.loads(serialized), 1, FAILURE)
    assert hint['path'] == str(path) and hint['sha256'] == source['sha256']
    assert (hint['generator'], hint['line_start'], hint['line_end']) == ('generate', 3, 6)
    assert (hint['stage_index'], hint['call_index'], hint['method']) == (1, 1, 'subtract')
    assert hint['confidence'] == 'single_candidate' and hint['candidate_lines'] == [6]
    assert source_location(source, 1, dict(stage='model_api.calls[0].create_brick'))['candidate_lines'] == [5]


def test_repeated_method_and_loop_are_hints(tmp_path):
    path = tmp_path / 'parts.py'
    path.write_text('class Builder:\n'
                    '    def parts(self):\n'
                    '        blocks = [dict(method="create_brick") for i in range(20)]\n'
                    '        subtract()\n'
                    '        self.subtract()\n')
    plan = dict(stages=[dict(calls=[dict(method='create_brick')] * 20 + [dict(method='subtract')])])
    source = capture_source(path, 'Builder.parts', plan)
    loop = source_location(source, 0, dict(stage='model_api.calls[19].create_brick'))
    assert loop['candidate_lines'] == [3]
    repeated = source_location(source, 0, dict(stage='model_api.calls[20].subtract'))
    assert repeated['confidence'] == 'multiple_candidates'
    assert repeated['candidate_lines'] == [4, 5]


def test_unmatched_or_dynamic_call_reports_only_generator(tmp_path):
    assert source_location(None, 1, FAILURE) == {}
    path = tmp_path / 'dynamic.py'
    path.write_text('def model(name): return dict(method=name)')
    source = capture_source(path, 'model', PLAN)
    dynamic = source_location(source, 1, FAILURE)
    assert dynamic['method'] == 'subtract' and dynamic['confidence'] == 'generator_only'
    for index, stage in [(-1, FAILURE), (0, FAILURE), (2, FAILURE), (1, {}),
                         (1, dict(stage='model_api.calls[0].subtract'))]:
        hint = source_location(source, index, stage)
        assert hint['candidate_lines'] == [] and hint['method'] is None


def test_call_helper_and_bounded_candidates(tmp_path):
    path = tmp_path / 'many.py'
    path.write_text('def model():\n    print("subtract")\n' + '    call("subtract", "x", "y")\n' * 20)
    source = capture_source(path, 'model', PLAN)
    hint = source_location(source, 1, FAILURE)
    assert hint['candidate_count'] == 20 and hint['confidence'] == 'multiple_candidates'
    assert hint['candidate_lines'] == list(range(3, 19))


def test_require_file_and_unique_function(tmp_path):
    for path in ['relative.py', tmp_path / 'missing.py', tmp_path / 'model.txt']:
        with pytest.raises(ValueError, match='absolute'):
            capture_source(path, 'model', PLAN)
    path = tmp_path / 'ambiguous.py'
    path.write_text('def model(): pass\ndef model(): pass\nclass Builder: pass')
    for name in [None, 'model', 'missing', 'Builder', 'model()']:
        with pytest.raises(ValueError, match='function'):
            capture_source(path, name, PLAN)
    path.write_text('def model(): private_detail =')
    with pytest.raises(ValueError, match='parse') as caught:
        capture_source(path, 'model', PLAN)
    assert 'private_detail' not in str(caught.value)
