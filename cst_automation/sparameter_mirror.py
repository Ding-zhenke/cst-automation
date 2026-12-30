"""Generate and audit native CST T-solver mirror sets for reciprocal, single-mode ports."""

import argparse
from collections import Counter
from hashlib import sha256
from itertools import combinations_with_replacement
import json
from pathlib import Path
import re
import sys
import zlib


HISTORY_MEMBER = b'Model/3D/ModelHistory.json'
PORT_MEMBER = b'Model/3D/Model.dsn'
_METHOD = re.compile(r'(?:(Solver)\s*\.\s*|\.\s*)(ResetSParaSymm|DefSParaSymm|SParaSymmetry|SPara|Reset)\b(.*)', re.I)
_ROW = re.compile(r'"([1-9][0-9]*)\s*,\s*([1-9][0-9]*)"')
_QUOTED = r'"(?:[^"]|"")*"'
_LINE_TOKEN = re.compile(_QUOTED + r"|'[^\n]*|(?:^|(?<=:))[ \t]*Rem\b[^\n]*|:", re.I)
_POSSIBLE_METHOD = re.compile(r'(?:(\b\w+)\s*)?\.\s*(ResetSParaSymm|DefSParaSymm|SParaSymmetry|SPara|Reset)\b', re.I)


def _port(value):
    if type(value) not in (str, int) or not re.fullmatch('[1-9][0-9]*', str(value)):
        raise ValueError(f'Expected a positive integer port number, got {value!r}')
    return int(value)


def _mapping(spec):
    if not isinstance(spec, dict) or not isinstance(spec.get('port_mirror'), dict):
        raise ValueError('Supply a port_mirror object covering every port')
    mapping = {_port(i): _port(j) for i, j in spec['port_mirror'].items()}
    if len(mapping) != len(spec['port_mirror']) or not mapping:
        raise ValueError('Expected a nonempty map with unique port identifiers')
    if any(mapping.get(j) != i for i, j in mapping.items()):
        raise ValueError('The mirror map must contain both directions of each pair')
    return mapping


def _groups(mapping):
    groups = []
    for row in combinations_with_replacement(sorted(mapping), 2):
        image = tuple(sorted(mapping[i] for i in row))
        if row < image:
            groups.append((row, image))
    if not groups:
        raise ValueError('The specified reflection gives no distinct symmetry rows')
    return groups


def _native_row(row):
    return f'{row[1]},{row[0]}'


def _basis_reviewed(spec):
    return (spec.get('confirmed_equal_phase') is True and
            isinstance(spec.get('physical_basis'), str) and bool(spec['physical_basis'].strip()))


def _reviewed_mapping(spec):
    mapping = _mapping(spec)
    if not _basis_reviewed(spec):
        raise ValueError('Provide physical_basis and explicitly set confirmed_equal_phase to true')
    return mapping


def plan_mirror_excitations(spec):
    """Estimate source coverage for a full single-mode matrix under one reflection.

    Each fixed port needs its own reflection. One column per swapped pair
    determines its partner after permuting the receiving ports. Both sources
    remain in the plan when both have independent field requirements.
    """
    mapping = _reviewed_mapping(spec)
    required = spec.get('required_excitations', [])
    if not isinstance(required, list):
        raise ValueError('required_excitations must be a list of port numbers')
    sources = {_port(i) for i in required}
    if not sources.issubset(mapping):
        raise ValueError('required_excitations contains a port outside port_mirror')
    partners = []
    pairs = 0
    for port in sorted(mapping):
        other = mapping[port]
        if port > other:
            continue
        if port == other:
            sources.add(port)
            continue
        pairs += 1
        if port in sources and other in sources:
            continue
        representative = other if other in sources else port
        sources.add(representative)
        partners.append(dict(source=representative, mirrored=mapping[representative]))
    # Per swapped pair: one reflection group, one per fixed port, and
    # two transmission groups shared with each other swapped pair.
    return dict(port_count=len(mapping), symmetry_group_count=pairs * (len(mapping) - pairs),
                planned_excitations=sorted(sources), planned_count=len(sources),
                mirrored_columns=partners, potential_saved_count=len(mapping) - len(sources))


def generate_mirror_vba(spec):
    """Return a configuration-only Solver history block, using reviewed scalar equality."""
    groups = _groups(_reviewed_mapping(spec))
    lines = ['With Solver', ' .ResetSParaSymm']
    for group in groups:
        lines.append(' .DefSParaSymm')
        lines.extend(f' .SPara "{_native_row(row)}"' for row in group)
    lines.extend((' .SParaSymmetry "True"', 'End With'))
    return '\n'.join(lines)


def _saved_inputs(path):
    if path.suffix.lower() == '.cst':
        from cst_solver.postprocessing.builtin_templates import _archived

        members = _archived(path, {HISTORY_MEMBER, PORT_MEMBER})
        if HISTORY_MEMBER not in members:
            raise ValueError('The saved CST archive has no Model/3D/ModelHistory.json')
        return members[HISTORY_MEMBER], members.get(PORT_MEMBER), 'cst_archive'
    if path.name.casefold() != 'modelhistory.json':
        raise ValueError('Supply a saved .cst or ModelHistory.json')
    dsn = path.with_name('Model.dsn')
    return path.read_bytes(), dsn.read_bytes() if dsn.is_file() else None, 'history_file'


def _statements(code):
    """Yield logical VBA statements with the original physical lines for evidence."""
    source = []
    text = ''
    for number, raw in enumerate(code, 1):
        source.append(raw)
        # Apostrophes inside a quoted string and doubled quotes belong to its value.
        comment = next((t.start() for t in _LINE_TOKEN.finditer(raw)
                        if t[0] != ':' and not t[0].startswith('"')), len(raw))
        physical = raw[:comment].rstrip()
        if re.search(r'\s_$', physical) and number < len(code):
            text += physical[:-1]
            continue
        text += physical
        offset = 0
        # A colon ends a statement outside of strings. A Rem statement comments
        # through the rest of the logical line, including later colons.
        ends = [t.start() for t in _LINE_TOKEN.finditer(text) if t[0] == ':']
        for end in [*ends, len(text)]:
            part = text[offset:end].strip()
            if re.match(r'^Rem\b', part, re.I):
                break
            if part:
                yield number - len(source) + 1, '\n'.join(source), part
            offset = end + 1
        source, text = [], ''


def _history_state(history):
    """Replay direct, literal Solver symmetry commands and preserve their locations."""
    if not isinstance(history, dict) or not isinstance(history.get('history'), list):
        raise ValueError('Expected a CST ModelHistory object with history entries')
    groups, resets, switches, errors = [], [], [], []
    enabled = None
    last_definite = {'groups': (-1, -1), 'enabled': (-1, -1)}
    for index, block in enumerate(history['history']):
        code = block.get('code') if isinstance(block, dict) else None
        if isinstance(code, str):
            code = code.splitlines()
        if not isinstance(code, list) or any(not isinstance(line, str) for line in code):
            raise ValueError(f'Unsupported code at history entry {index}')
        scopes = []
        control_depth = 0
        in_other_procedure = False
        single_line_if = None
        for ordinal, (line_number, raw, line) in enumerate(_statements(code)):
            context = dict(history_index=index, caption=block.get('caption'), line=line_number,
                           statement_index=ordinal, native=raw)
            position = (index, ordinal)
            procedure = re.match(r'^(?:(?:Private|Public)\s+)?(Sub|Function)\s+(\w+)', line, re.I)
            if procedure:
                in_other_procedure = procedure[1].lower() != 'sub' or procedure[2].lower() != 'main'
            elif re.fullmatch(r'End\s+(?:Sub|Function)', line, re.I):
                in_other_procedure = False
            with_object = re.fullmatch(r'With\s+(.+)', line, re.I)
            if with_object:
                scopes.append(with_object[1].strip().casefold())
                continue
            if re.fullmatch(r'End\s+With', line, re.I):
                if scopes:
                    scopes.pop()
                continue
            if re.fullmatch(r'If\s+.+\s+Then|For\s+.+|Do(?:\s+.*)?|While\s+.+|Select\s+Case\s+.+', line, re.I):
                control_depth += 1
            elif re.fullmatch(r'End\s+(?:If|Select)|Next(?:\s+.*)?|Loop(?:\s+.*)?|Wend', line, re.I):
                control_depth = max(0, control_depth - 1)
            elif re.match(r'^If\b', line, re.I):
                single_line_if = line_number
            match = _METHOD.fullmatch(line)
            if not match:
                outside_strings = re.sub(_QUOTED, '""', line)
                for occurrence in _POSSIBLE_METHOD.finditer(outside_strings):
                    method = occurrence[2].lower()
                    # The word just before a relative call can be VBA's Then, Else or Call.
                    owner = (occurrence[1] or '').lower()
                    relative = owner in ('', 'then', 'else', 'call') and scopes and scopes[-1] == 'solver'
                    if method == 'reset' and owner != 'solver' and not relative:
                        continue
                    affects = ['enabled'] if method == 'sparasymmetry' else ['groups']
                    if method == 'reset':
                        affects = ['groups', 'enabled']
                    errors.append(dict(**context, reason='unsupported_solver_statement', affects=affects))
                continue
            if not match[1] and (not scopes or scopes[-1] != 'solver'):
                continue
            method, arguments = match[2].lower(), match[3].strip()
            affects = ['enabled'] if method == 'sparasymmetry' else ['groups']
            if method == 'reset' or ':' in arguments:
                affects = ['groups', 'enabled']
            if control_depth or in_other_procedure or single_line_if == line_number:
                errors.append(dict(**context, reason='conditional_solver_statement', affects=affects))
            elif method in ('reset', 'resetsparasymm') and not arguments:
                resets.append(dict(**context, previous_groups=len(groups)))
                groups = []
                last_definite['groups'] = position
                if method == 'reset':
                    enabled = None
                    last_definite['enabled'] = position
            elif method == 'defsparasymm' and not arguments:
                groups.append(dict(definition=context, rows=[]))
            elif method == 'sparasymmetry' and arguments.lower() in ('"true"', '"false"', 'true', 'false'):
                enabled = arguments.strip('"').lower() == 'true'
                last_definite['enabled'] = position
                switches.append(dict(**context, enabled=enabled))
            elif method == 'spara' and groups and (row := _ROW.fullmatch(arguments)):
                groups[-1]['rows'].append(dict(**context, ports=tuple(map(int, row.groups()))))
            else:
                errors.append(dict(**context, reason='malformed_or_orphan_solver_statement', affects=affects))
    for error in errors:
        where = (error['history_index'], error['statement_index'])
        error['unresolved'] = [field for field in error['affects'] if where > last_definite[field]]
    return enabled, groups, resets, switches, errors


def _port_inventory(raw):
    if raw is None:
        return None
    text = raw.decode('latin1')
    names = re.search(r'^Portnames:\s*([^\r\n]*)', text, re.M)
    modes = re.search(r'^Modenumbers:\s*([^\r\n]*)', text, re.M)
    count = re.search(r'^Number of ports:\s*(\d+)', text, re.M)
    if not names or not modes or not count:
        raise ValueError('Unsupported Model.dsn port inventory')
    values = re.findall(r'"([^"]+)"', names[1])
    numbers = [_port(port) for port in values]
    mode_numbers = [int(mode) for mode in modes[1].split()]
    if len(numbers) != int(count[1]) or len(numbers) != len(mode_numbers):
        raise ValueError('Inconsistent count in the saved Model.dsn port inventory')
    return dict(ports=numbers, modes=mode_numbers, sha256=sha256(raw).hexdigest())


def verify_saved_mirror(path, spec):
    """Compare reviewed port-map orbits with the final declarative settings in saved history."""
    path = Path(path)
    mapping = _mapping(spec)
    expected = set(_groups(mapping))
    raw, dsn, source = _saved_inputs(path)
    enabled, groups, resets, switches, errors = _history_state(json.loads(raw))
    inventory = _port_inventory(dsn)
    issues = []
    if inventory and (set(inventory['ports']) != set(mapping) or
                      len(inventory['ports']) != len(mapping) or any(mode != 1 for mode in inventory['modes'])):
        issues.append('port_map_or_mode_mismatch')
    unknown = {field for error in errors for field in error['unresolved']}
    if 'enabled' in unknown:
        enabled = None
    if enabled is not True:
        issues.append('enable_switch_unverified_or_off')
    if unknown:
        issues.append('unsupported_history')
    found, counts = set(), Counter()
    for group in groups:
        native = [tuple(r['ports']) for r in group['rows']]
        rows = [tuple(sorted(pair)) for pair in native]
        counts.update(rows)
        unique = tuple(sorted(set(rows)))
        problems = []
        if len(unique) < 2:
            problems.append('reciprocal_only' if len(set(native)) > 1 else 'too_few_distinct_rows')
        if len(unique) != len(rows):
            problems.append('duplicate_row')
        if any(i < j for i, j in native):
            problems.append('noncanonical_native_order')
        if unique not in expected:
            problems.append('unexpected_group')
        group['problems'] = problems
        issues.extend(problems)
        found.add(unique)
    missing = sorted(expected - found)
    duplicates = sorted(row for row, n in counts.items() if n > 1)
    if missing:
        issues.append('missing_groups')
    if duplicates:
        issues.append('repeated_reference_rows')
    if not _basis_reviewed(spec):
        issues.append('physical_basis_unconfirmed')
    return dict(matches=not issues, issues=sorted(set(issues)), source=source,
                path=str(path.resolve()), history_sha256=sha256(raw).hexdigest(),
                history_member=HISTORY_MEMBER.decode() if source == 'cst_archive' else None,
                port_mirror=mapping, physical_basis=spec.get('physical_basis'),
                confirmed_equal_phase=spec.get('confirmed_equal_phase') is True, port_inventory=inventory,
                enabled=enabled, expected_group_count=len(expected),
                effective_group_count=None if 'groups' in unknown else len(groups),
                missing_groups=missing, duplicate_rows=duplicates, groups=groups, resets=resets,
                enable_history=switches, unsupported_statements=errors)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(required=True, dest='command')
    sub.add_parser('plan', help='estimate independent full-matrix excitations').add_argument('spec', type=Path)
    sub.add_parser('generate', help='print a configuration-only VBA block').add_argument('spec', type=Path)
    verify = sub.add_parser('verify', help='audit a saved native project or history')
    verify.add_argument('spec', type=Path)
    verify.add_argument('project', type=Path)
    args = parser.parse_args(argv)
    try:
        spec = json.loads(args.spec.read_bytes())
        if args.command == 'plan':
            print(json.dumps(plan_mirror_excitations(spec), indent=2))
            return 0
        if args.command == 'generate':
            print(generate_mirror_vba(spec))
            return 0
        report = verify_saved_mirror(args.project, spec)
        print(json.dumps(report, indent=2))
        return 0 if report['matches'] else 1
    except (OSError, ValueError, RuntimeError, zlib.error) as exc:
        print(str(exc), file=sys.stderr)
        return 2


if __name__ == '__main__':
    sys.exit(main())
