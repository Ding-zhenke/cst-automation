"""Offline comparison of CST EM data and the circuit's required input."""
import hashlib
import json
from collections.abc import Mapping
from pathlib import Path

from .em_network import finite, sha, text

__all__ = ['review_handoff']

_HZ = {'Hz': 1, 'kHz': 10**3, 'MHz': 10**6, 'GHz': 10**9, 'THz': 10**12}


def _interface(data):
    if not isinstance(data, Mapping):
        raise ValueError('Explicit source and target mappings required')
    text(data.get('project_id'))
    if 'em_job_id' in data:
        text(data['em_job_id'])
    if 'saved_digest' in data:
        sha(data['saved_digest'])
    run = data.get('run_id')
    if type(run) is not int or run < 0:
        raise ValueError('Nonnegative integer Run ID required')
    ports = data.get('port_order')
    if not isinstance(ports, (list, tuple)) or not 1 <= len(ports) <= 128:
        raise ValueError('Explicit ordered ports required')
    for port in ports:
        if type(port) is not int or port <= 0:
            text(port)
    if len({str(p) for p in ports}) != len(ports):
        raise ValueError('Duplicate port in port_order')
    finite(data.get('reference_ohm'), positive=True)
    if not 0 <= finite(data.get('fmin_hz')) <= finite(data.get('fmax_hz')):
        raise ValueError('Invalid band in Hz')


def _reference(value, expected):
    if isinstance(value, list) and value:
        for item in value:
            _reference(item, expected)
    elif isinstance(value, dict):
        if finite(value.get('imag')) != 0:
            raise ValueError('Complex native reference requires a separate normalization review')
        _reference(value.get('real'), expected)
    elif finite(value, positive=True) != expected:
        raise ValueError('Native reference differs from declared common reference')


def _check_export(source, target, manifest_path):
    """Check the exact Result.export_touchstone_sweep format in one streaming pass."""
    if not manifest_path or not target.get('network_path'):
        raise ValueError('ADS requires manifest_path and target network_path')
    path = Path(target['network_path'])
    if not path.is_absolute():
        raise ValueError('Resolve the ADS network_path against the simulator workdir')
    manifest = json.loads(Path(manifest_path).read_text(encoding='utf-8-sig'))
    n, run = len(source['port_order']), source['run_id']
    ref = source['reference_ohm']
    if (not isinstance(manifest, dict) or manifest.get('schema_version') != 1
            or type(manifest.get('port_count')) is not int
            or manifest.get('status') != 'complete' or manifest.get('port_count') != n
            or manifest.get('source_tree_path') != r'1D Results\S-Parameters\S1,1'
            or manifest.get('renormalized') is not False
            or finite(manifest.get('reference_ohm'), positive=True) != ref):
        raise ValueError('CST EM export type, port count or reference differs')
    cases = manifest.get('cases')
    if (not isinstance(cases, list) or manifest.get('case_count') != len(cases)
            or any(not isinstance(c, dict) or type(c.get('run_id')) is not int for c in cases)):
        raise ValueError('Invalid export cases')
    matches = [c for c in cases if c['run_id'] == run]
    if len(matches) != 1 or matches[0].get('file') != f'run_{run}.s{n}p':
        raise ValueError('Missing or ambiguous saved EM Run ID')
    case = matches[0]
    sha(source.get('sha256'))
    if case.get('sha256') != source['sha256'] or path.suffix.lower() != f'.s{n}p':
        raise ValueError('Reviewed network hash or port count differs')
    unit = manifest.get('frequency_unit')
    if (not isinstance(unit, str) or unit not in _HZ
            or any(finite(case.get(f)) * _HZ[unit] != source[f + '_hz']
                   for f in ('fmin', 'fmax'))):
        raise ValueError('Source and manifest frequency bounds differ')
    if (type(case.get('samples')) is not int or not isinstance(case.get('parameters'), dict)
            or not isinstance(case.get('normalization'), dict)):
        raise ValueError('Missing export metadata')
    native = case['normalization'].get('native_reference_impedance')
    if native is not None:
        _reference(native, ref)

    digest = hashlib.sha256()
    width = 1 + 2*n*n
    count = offset = 0
    first = last = None
    with path.open('rb') as stream:
        for index, raw in enumerate(stream):
            digest.update(raw)
            line = raw.decode('utf-8').strip()
            if index == 0:
                if line != f'! CST Run ID: {run}':
                    raise ValueError('Network Run ID differs')
            elif index == 1:
                prefix = '! Parameters: '
                if not line.startswith(prefix) or json.loads(line[len(prefix):]) != case['parameters']:
                    raise ValueError('Network parameters differ')
            elif index == 2:
                if line.split() != ['#', unit, 'S', 'RI', 'R', format(ref, '.17g')]:
                    raise ValueError('Network units, reference or format differs')
            else:
                for token in line.split():
                    value = finite(float(token))
                    if offset == 0:
                        if last is not None and value <= last:
                            raise ValueError('Unordered network frequency axis')
                        if first is None:
                            first = value
                        last = value
                        count += 1
                    offset = (offset + 1) % width
    if (offset or not count or count != case.get('samples')
            or first != case['fmin'] or last != case['fmax']):
        raise ValueError('Network samples or frequency bounds differ')
    if digest.hexdigest() != source['sha256']:
        raise ValueError('Network file hash differs')
    return digest.hexdigest(), native is not None


def review_handoff(route, source, target, *, manifest_path=None):
    """Compare supplied EM and circuit records offline. Raise ValueError on a mismatch.

    Both require project_id, run_id, port_order, reference_ohm, fmin_hz, fmax_hz.
    'cst' compares same-project records without a file. Current Run 0 additionally
    requires matching em_job_id and saved_digest. 'ads' checks source.sha256 and
    target.network_path against a saved Result.export_touchstone_sweep manifest.
    Coverage here means endpoint containment, not accuracy between samples.
    """
    if route not in ('cst', 'ads'):
        raise ValueError("Select route 'cst' or 'ads'")
    _interface(source)
    _interface(target)
    for key in ('project_id', 'run_id', 'reference_ohm', 'em_job_id', 'saved_digest'):
        if source.get(key) != target.get(key):
            raise ValueError(f'{key} differs')
    if list(source['port_order']) != list(target['port_order']):
        raise ValueError('port_order differs')
    if source['fmin_hz'] > target['fmin_hz'] or source['fmax_hz'] < target['fmax_hz']:
        raise ValueError('Required circuit frequencies exceed the EM band')
    digest, observed = None, False
    if route == 'ads':
        if not source['run_id']:
            raise ValueError('ADS requires a saved positive EM Run ID')
        digest, observed = _check_export(source, target, manifest_path)
    elif manifest_path is not None or 'network_path' in target:
        raise ValueError('The cst route is for the intrinsic same-project EM block')
    elif not source['run_id']:
        text(source.get('em_job_id'))
        sha(source.get('saved_digest'))
    return dict(route=route, project_id=source['project_id'], run_id=source['run_id'],
                port_order=list(source['port_order']), reference_ohm=source['reference_ohm'],
                fmin_hz=source['fmin_hz'], fmax_hz=source['fmax_hz'],
                network_sha256=digest, export_reference_observed=observed,
                solver_verified=False)
