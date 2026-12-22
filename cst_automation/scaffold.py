"""Offline starter catalog. Only import a writer after validating its selection."""
from importlib import import_module
from pathlib import Path


CATALOG = {
    'model': dict(templates=['microstrip', 'periodic-cell'], inputs=['inputs.json'],
                  command='python model.py --summary',
                  outputs=['output/preview.svg', 'output/stages.json', 'output/plan.json'],
                  scope='Review the parameterized preview before any build.'),
    'sweep': dict(templates=['two-state', 'grid'], inputs=['sweep.json'],
                  command='python sweep.py --summary',
                  outputs=['output/<batch>/cases.json', 'output/<batch>/sequences.json'],
                  scope='Plan coupled states or independent axes without configuring CST.'),
    'analysis': dict(templates=['sparameter'], inputs=['analysis.json'],
                     command='python analyze.py --summary',
                     outputs=['output/<batch>/summary.json', 'output/<batch>/curves.svg'],
                     scope='Analyze existing CSV data and write per-case reports.'),
    'project': dict(templates=['workflow'], inputs=['workflow.json', 'local.json'],
                    command='python project.py --summary',
                    outputs=['output/summary.json', 'output/history.jsonl'],
                    scope='Review the checklist locally. Use project.py --status for original session receipts.'),
}


def describe(kind=None):
    if kind is None:
        return {'kinds': {name: spec['templates'] for name, spec in CATALOG.items()}}
    spec = CATALOG[kind]
    return {'kind': kind, 'default': spec['templates'][0], **spec}


def initialize(kind, directory=None, template=None):
    spec = describe(kind)
    if template is None:
        template = spec['default']
    if template not in spec['templates']:
        raise ValueError(f"Unknown {kind} template. Choose from {', '.join(spec['templates'])}")
    writer = import_module(f'.scaffold_{kind}', __package__).write_project
    root = Path(kind if directory is None else directory).absolute()
    # Exclusive creation protects even empty destinations and dangling links.
    root.mkdir(parents=True, exist_ok=False)
    writer(root, template)
    return {'ok': True, 'directory': str(root), 'kind': kind, 'template': template,
            'command': spec['command'], 'inputs': spec['inputs'], 'outputs': spec['outputs']}
