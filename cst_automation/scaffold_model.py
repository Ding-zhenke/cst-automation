"""Offline source templates for new parameterized MWS designs."""
import json
import math
from pathlib import Path


_COMMON = {
    'fmin': (1, 'Lower model frequency (GHz)'),
    'fmax': (10, 'Upper model frequency (GHz)'),
    'eps_r': (3.55, 'Relative substrate permittivity (dimensionless)'),
    'sub_h': (0.8, 'Substrate thickness (mm)'),
    'metal_t': (0.035, 'PEC thickness (mm)'),
    'air_gap': (5, 'Vacuum spacing at open boundaries (mm)'),
}
_DESIGNS = {
    'microstrip': {
        'board_l': (30, 'Board length along X (mm)'),
        'board_w': (12, 'Board width along Y (mm)'),
        'strip_w': (1.8, 'Signal strip width along Y (mm)'),
        'port_z': (50, 'Discrete port reference impedance (ohm)'),
    },
    'periodic-cell': {
        'period': (12, 'Cell period in X and Y (mm)'),
        'patch_w': (8, 'Square patch side (mm)'),
    },
}


def read_inputs(path, notes):
    values = json.loads(path.read_text(encoding='utf-8-sig'))
    if not isinstance(values, dict) or values.keys() != notes.keys():
        raise ValueError(f'Expected parameters: {", ".join(notes)}')
    for name, value in values.items():
        if (type(value) not in (int, float) or not math.isfinite(value)
                or value < 0 or (value == 0 and name != 'fmin')):
            raise ValueError(f'Invalid {name}: {notes[name]}')
    if values['fmin'] >= values['fmax']:
        raise ValueError('Require 0 <= fmin < fmax')
    return values


def save_json(path, data):
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False, allow_nan=False) + '\n',
                    encoding='utf-8')


_HEADER = '''"""Edit the design here. Run with Python to prepare review files offline."""
import argparse
import json
from pathlib import Path

from cst_automation.model_plan import prepare_build
from cst_automation.scaffold_model import read_inputs, save_json, write_preview

ROOT = Path(__file__).resolve().parent
OUT = ROOT / 'output'
NOTES = {notes}


def call(method, *args, **kwargs):
    return dict(method=method, args=list(args), kwargs=kwargs)


def generate():
    p = read_inputs(ROOT / 'inputs.json', NOTES)
    parameters = [call('set_units', length='mm', frequency='GHz')]
    parameters += [call('para', key, p[key], expression=note) for key, note in NOTES.items()]
    materials = [call('create_material_custom', 'Substrate', 'eps_r', 1, 0, color='#96CADD')]
    h, t = p['sub_h'], p['metal_t']
    # Centered layers: name, material, X and Y size parameters, bottom and top Z.
    z = {{'-metal_t': -t, 0: 0, 'sub_h': h, 'sub_h+metal_t': h + t}}
'''

_MICROSTRIP = '''    if p['strip_w'] >= p['board_w']:
        raise ValueError('Require strip_w < board_w')
    layers = [
        ('board', 'Substrate', 'board_l', 'board_w', 0, 'sub_h'),
        ('ground', 'PEC', 'board_l', 'board_w', '-metal_t', 0),
        ('strip', 'PEC', 'board_l', 'strip_w', 'sub_h', 'sub_h+metal_t'),
    ]
    calls, expected = [], {}
    for number, x, location in [(1, '-board_l/2', -p['board_l']/2),
                                (2, 'board_l/2', p['board_l']/2)]:
        # Pick the strip underside first, then the same width on the ground.
        calls += [
            call('pick_clear'),
            call('set_edge', x, '-strip_w/2', 'sub_h', x, 'strip_w/2', 'sub_h'),
            call('set_edge', x, '-strip_w/2', 0, x, 'strip_w/2', 0),
            call('create_discrete_face_port', 'port_z', number, p1=[x, 0, 'sub_h'], p2=[x, 0, 0]),
        ]
        expected[str(number)] = dict(start=[location, 0, h], end=[location, 0, 0],
                                     properties=dict(impedance_ohms=p['port_z']))
    ports = dict(kind='ports', calls=calls, inspect=dict(discrete_port_ids=[1, 2]),
                 expect=dict(discrete_ports=expected))
    settings = [
        call('set_background', 'Vacuum', xmin_space='air_gap', xmax_space='air_gap',
             ymin_space='air_gap', ymax_space='air_gap', zmin_space='air_gap', zmax_space='air_gap'),
        call('boundary', xmin='open', xmax='open', ymin='open', ymax='open', zmin='open', zmax='open'),
    ]
'''

_CELL = '''    if p['patch_w'] >= p['period']:
        raise ValueError('Require patch_w < period')
    layers = [
        ('board', 'Substrate', 'period', 'period', 0, 'sub_h'),
        ('patch', 'PEC', 'patch_w', 'patch_w', 'sub_h', 'sub_h+metal_t'),
    ]
    # The unit-cell boundaries create the ports. Place the planes before setting modes.
    ports = dict(kind='ports', calls=[
        call('boundary', xmin='unit cell', xmax='unit cell', ymin='unit cell', ymax='unit cell',
             zmin='open', zmax='open'),
        call('set_background', 'Vacuum', zmin_space='air_gap', zmax_space='air_gap'),
        call('create_floquet_port', 'Zmin', 2, reference_plane_distance=0),
        call('create_floquet_port', 'Zmax', 2, reference_plane_distance=0)],
        unverified='Check both Floquet planes, mode counts and polarizations in CST.')
    settings = []
'''

_FOOTER = '''
    geometry, solids, dimensions = [], {}, {}
    for name, material, x, y, bottom, top in layers:
        geometry.append(call('create_brick', f'-{x}/2', f'{x}/2', f'-{y}/2', f'{y}/2',
                             bottom, top, name, material=material))
        dimensions[name] = (p[x], p[y], z[bottom], z[top])
        volume = p[x] * p[y] * (z[top] - z[bottom])
        solids['component1:' + name] = dict(material=material, volume=volume)

    settings.append(call('set_frequency_range', 'fmin', 'fmax'))
    stages = [
        dict(kind='parameters', calls=parameters, inspect=dict(parameter_names=list(NOTES))),
        dict(kind='materials', calls=materials,
             unverified='Verify substrate permittivity separately from material assignment.'),
        dict(kind='geometry', calls=geometry, expect=dict(solids=solids)),
        ports,
        dict(kind='settings', calls=settings,
             unverified='Verify model band, background and boundaries in CST.'),
    ]
    OUT.mkdir(exist_ok=True)
    preview = OUT / 'preview.svg'
    write_preview(preview, p, dimensions)
    plan = prepare_build(stages, preview=preview)
    save_json(OUT / 'stages.json', stages)
    save_json(OUT / 'plan.json', plan)
    return plan


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--summary', action='store_true', help='Print a JSON summary')
    args = parser.parse_args()
    plan = generate()
    if args.summary:
        print(json.dumps(dict(digest=plan['digest'], preview=plan['preview'],
                              plan=str(OUT / 'plan.json'), stages=str(OUT / 'stages.json'),
                              calls={s['kind']: len(s['calls']) for s in plan['stages']})))
    else:
        print(plan['digest'])
'''


def write_preview(path, p, layers):
    """Draw two undistorted views from the same layer extents as the native checks."""
    microstrip = 'strip' in layers
    length, width, _, _ = layers['board']
    gap = p['air_gap']
    domain_x = length + 2 * gap if microstrip else length
    domain_y = width + 2 * gap if microstrip else width
    zmin = min(layer[2] for layer in layers.values()) - gap
    zmax = max(layer[3] for layer in layers.values()) + gap
    svg = ['<svg xmlns="http://www.w3.org/2000/svg" width="900" height="590" '
           'viewBox="0 0 900 590" font-family="Arial,sans-serif" font-size="16" fill="#193647">',
           '<rect width="900" height="590" fill="white"/>']

    def text(x, y, value, size=16):
        svg.append(f'<text x="{x}" y="{y}" font-size="{size}">{value}</text>')

    def rect(key, x, y, w, h, fill, stroke=''):
        svg.append(f'<rect id="{key}" x="{x}" y="{y}" width="{w}" height="{h}" '
                   f'fill="{fill}" {stroke}/>')

    def port(x1, y1, x2, y2):
        svg.append(f'<line x1="{x1}" y1="{y1}" x2="{x2}" y2="{y2}" '
                   'stroke="#882E83" stroke-width="3"/>')

    text(25, 34, 'Microstrip line' if microstrip else 'Periodic square patch', 24)
    text(25, 67, 'Top    +X right    +Y up')
    text(25, 360, 'Section at Y = 0    +X right    +Z up')
    for view, cy, span in [('top', 199, domain_y), ('section', 470, zmax - zmin)]:
        scale = min(500 / domain_x, (230 if view == 'top' else 175) / span)
        cx = 286
        zero = cy + (zmax + zmin) * scale / 2
        rect(view + '-domain', cx - domain_x * scale / 2, cy - span * scale / 2,
             domain_x * scale, span * scale, 'none', 'stroke="#536D79" stroke-dasharray="5 3"')
        for name, (x, y, bottom, top) in layers.items():
            if view == 'top' and name == 'ground':
                continue
            y0, height = (cy - y * scale / 2, y) if view == 'top' else (zero - top * scale, top - bottom)
            rect(view + '-' + name, cx - x * scale / 2, y0, x * scale, height * scale,
                 '#96CADD' if name == 'board' else '#D55E00')
        if microstrip:
            half = p['strip_w'] * scale / 2
            start, end = (cy - half, cy + half) if view == 'top' else (zero - p['sub_h'] * scale, zero)
            for sign in (-1, 1):
                x = cx + sign * length * scale / 2
                port(x, start, x, end)
        elif view == 'section':
            for z in (zmin, zmax):
                y = zero - z * scale
                port(cx - length * scale / 2, y, cx + length * scale / 2, y)

    text(580, 35, 'Parameters    mm / GHz', 19)
    for i, (name, value) in enumerate(p.items()):
        text(580, 72 + 25 * i, name)
        text(710, 72 + 25 * i, value)
    for i, (label, color) in enumerate([('Substrate', '#96CADD'), ('PEC', '#D55E00'), ('Ports', '#882E83')]):
        rect(f'key-{i}', 580, 344 + i * 25, 17, 14, color)
        text(610, 357 + i * 25, label)
    lines = (['P1 left, P2 right at board ends', 'Strip underside to ground (−Z)',
              'Contact width = strip_w', 'port_z in ohms'] if microstrip else
             ['X / Y unit cell, open along Z', 'Zmax down, Zmin up', 'Two Floquet modes per face',
              'Reference offset = 0 mm'])
    for i, line in enumerate(lines):
        text(580, 448 + 25 * i, line)
    text(580, 565, 'Dashed outline = domain')
    path.write_text('\n'.join(svg + ['</svg>']), encoding='utf-8')


def write_project(root: Path, template: str):
    """Populate a new directory. Only running model.py generates a review plan."""
    if template not in _DESIGNS:
        raise ValueError(f'Unknown model template: {template}')
    fields = {**_COMMON, **_DESIGNS[template]}
    notes = {key: note for key, (_, note) in fields.items()}
    body = _MICROSTRIP if template == 'microstrip' else _CELL
    review = (
        '微带沿 X 轴布置。端口 1、2 分别位于左、右板端，接触面由信号带底边指向地。'
        'port_z 是端口参考阻抗（Ω），请另行核验传输线匹配。'
        if template == 'microstrip' else
        '方形贴片沿 X、Y 周期重复。Zmin 和 Zmax 开放，各取两个 Floquet 模式。'
        '请在 CST 核对极化、模式顺序及参考面，并按频带检查是否需要更多模式。'
    )
    source = _HEADER.format(notes=json.dumps(notes, indent=4)) + body + _FOOTER
    (root / 'output').mkdir()
    (root / 'model.py').write_text(source, encoding='utf-8')
    save_json(root / 'inputs.json', {key: value for key, (value, _) in fields.items()})
    (root / 'README.md').write_text(f"""# {template} 离线建模

在已安装 cst-automation 的 Python 环境中，编辑本目录的 `inputs.json`。
长度单位为 mm，频率单位为 GHz。参数含义见 `model.py` 中的 `NOTES`。
基板为无损介质，导体为 PEC。默认尺寸和频带仅供演示。
{review}

在本目录执行 `python model.py --summary`，成功后会输出摘要、文件路径和各阶段调用数。
省略 `--summary` 仅打印计划摘要值。两种方式都重新生成以下文件。

- `output/preview.svg` 展示俯视图和剖面，各视图内等比例。
- `output/stages.json` 列出参数、材料、实体、端口和设置，以及待核验项。
- `output/plan.json` 绑定预览绝对路径、内容和阶段。移动目录后请重新生成。

核对尺寸、端口、边界和频带后再记录审阅通过的 digest。生成失败时请勿使用旧输出。
在所属会话单独提交建模任务时使用 `--source` 指向本目录 `model.py` 的绝对路径，
并指定 `--generator generate`。修改设计后重新生成并审阅。脚本不启动 CST 或求解，
不验证实际端口、材料属性、模式或匹配性能。
""", encoding='utf-8')
