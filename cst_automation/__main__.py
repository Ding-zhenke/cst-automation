"""Offline starter projects, API discovery, build plans, circuit handoffs and CSV analysis."""
import argparse
import json
from pathlib import Path

from cst_solver.failures import structured_error


class _Parser(argparse.ArgumentParser):
    def error(self, message):
        raise ValueError(message)


def main(argv=None):
    """Print JSON; return 0 for success, 2 for arguments, 1 for API/file failure."""
    parser = _Parser(description=__doc__)
    commands = parser.add_subparsers(dest='command', required=True)
    api = commands.add_parser('api', help='Find installed APIs or scenario contracts without SDK access')
    api.add_argument('query')
    api.add_argument('--limit', type=int, default=10)
    api.add_argument('--brief', action='store_true', help='Compact signatures and script references')
    magus = commands.add_parser('magus', help='Search local Antenna Magus sketches and reference dimensions')
    magus.add_argument('query', nargs='?', default='', help='Title or tags, e.g. patch, 端射')
    magus.add_argument('--id', type=int, dest='component_id')
    source = magus.add_mutually_exclusive_group()
    source.add_argument('--professional', dest='library', action='store_const', const='professional')
    source.add_argument('--examples', dest='library', action='store_const', const='examples')
    source.add_argument('--database', type=Path, help='Path to Examples/antennamagus.db')
    source.add_argument('--reference', type=Path, help='Local SI reference JSON and adjacent PNGs')
    target = magus.add_mutually_exclusive_group()
    target.add_argument('--frequency-ghz', type=float)
    target.add_argument('--band-ghz', type=float, nargs=2, metavar=('LOW', 'HIGH'))
    magus.add_argument('--fixed-mm', nargs=2, action='append', default=[], metavar=('NAME', 'MM'))
    magus.add_argument('--output-dir', type=Path, help='New directory for sketches, HTML and JSON')
    from .scaffold import CATALOG
    init = commands.add_parser('init', help='Create an editable offline starter in a new directory')
    init.add_argument('kind', choices=CATALOG)
    init.add_argument('directory', nargs='?', type=Path, help='New directory (default: KIND)')
    init.add_argument('--template', help='See scaffold describe KIND for supported names')
    scaffold = commands.add_parser('scaffold', help='Browse available offline starters')
    actions = scaffold.add_subparsers(dest='action', required=True)
    actions.add_parser('list', help='List starter kinds and templates')
    actions.add_parser('describe', help='Show inputs, commands and outputs').add_argument('kind', choices=CATALOG)
    build = commands.add_parser('prepare-build', help='Check a model plan and bind its preview offline')
    build.add_argument('--stages', required=True, type=Path, help='UTF-8 JSON array of ordered build stages')
    build.add_argument('--preview', required=True, type=Path, help='Preview file for this design')
    handoff = commands.add_parser('review-handoff', help='Check a CST or ADS circuit handoff offline')
    handoff.add_argument('--input', required=True, type=Path, help='UTF-8 JSON arguments for review_handoff')
    analyze = commands.add_parser('analyze', help='Analyze existing CSV data and save reports')
    analyze.add_argument('csv_path')
    analyze.add_argument('--output-dir', required=True)
    analyze.add_argument('--metric', required=True)
    analyze.add_argument('--threshold-db', type=float, required=True)
    analyze.add_argument('--criterion', choices=('below', 'above'), default='below')
    analyze.add_argument('--band', type=float, nargs=2)
    analyze.add_argument('--max-gap-ghz', type=float)
    analyze.add_argument('--resonance-kind', choices=('min', 'max'))
    analyze.add_argument('--min-prominence-db', type=float, default=0.0)
    analyze.add_argument('--title', default='CST S-parameter report')
    try:
        args = parser.parse_args(argv)
        if args.command == 'api':
            from .discovery import describe_api
            result = describe_api(args.query, limit=args.limit, brief=args.brief)
        elif args.command == 'magus':
            from .magus import lookup_magus
            fixed = dict(args.fixed_mm)
            if len(fixed) != len(args.fixed_mm):
                raise ValueError('Duplicate --fixed-mm dimension')
            result = lookup_magus(args.query, database=args.database, reference=args.reference,
                                  library=args.library or 'auto',
                                  component_id=args.component_id, frequency_ghz=args.frequency_ghz,
                                  band_ghz=args.band_ghz, fixed_mm=fixed, output_dir=args.output_dir)
            if len(result['matches']) > 1:
                result['matches'] = [{k: m[k] for k in ('id', 'title', 'reference_ghz', 'match',
                                                        'length_scale', 'warnings', 'catalog_key') if k in m}
                                     for m in result['matches']]
        elif args.command == 'init':
            from .scaffold import initialize
            result = initialize(args.kind, args.directory, args.template)
        elif args.command == 'scaffold':
            from .scaffold import describe
            result = describe(args.kind if args.action == 'describe' else None)
        elif args.command == 'prepare-build':
            from .model_plan import prepare_build
            stages = json.loads(args.stages.read_text(encoding='utf-8-sig'))
            result = prepare_build(stages, preview=args.preview)
        elif args.command == 'review-handoff':
            from .cosimulation import review_handoff
            request = json.loads(args.input.read_text(encoding='utf-8-sig'))
            if not isinstance(request, dict):
                raise ValueError('Handoff input must be a JSON object')
            try:
                result = review_handoff(**request)
            except TypeError as exc:
                raise ValueError(str(exc)) from exc
        else:
            from .recipes import analyze_s_parameter_file
            result = analyze_s_parameter_file(
                args.csv_path, output_dir=args.output_dir, metric=args.metric,
                threshold_db=args.threshold_db, criterion=args.criterion,
                band=tuple(args.band) if args.band is not None else None,
                max_gap_ghz=args.max_gap_ghz, resonance_kind=args.resonance_kind,
                min_prominence_db=args.min_prominence_db, title=args.title)
    except ValueError as exc:
        print(json.dumps({'ok': False, 'error': structured_error(
            'invalid_arguments', str(exc), stage='offline_validation',
            submission_state='not_submitted', next_step='Correct the arguments; no native work was submitted.')},
            ensure_ascii=False))
        return 2
    except Exception as exc:
        from .errors import AutomationError
        error = exc.to_dict() if isinstance(exc, AutomationError) else structured_error(
            'offline_operation_failed', str(exc), stage='offline_operation',
            submission_state='not_submitted', next_step='Inspect input and output paths before repeating the file operation.')
        print(json.dumps({'ok': False, 'error': error}, ensure_ascii=False))
        return 1
    print(json.dumps(result, ensure_ascii=False))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
