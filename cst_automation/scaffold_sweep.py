"""Generate and validate an offline CST parameter-study workspace."""

from bisect import bisect_left
import hashlib
from itertools import islice, product
import json
import math
from pathlib import Path
import tempfile

import numpy as np

from cst_solver.simulation.sweep import sweep_code
from cst_automation.touchstone import FREQUENCY_UNITS


_TEMPLATES = {
    'two-state': {
        'basis': 'example-model-v1',
        'units': {'R': 'ohm', 'C': 'pF'},
        'states': [
            {'name': 'OFF', 'parameters': {'R': 10000, 'C': 0.1}},
            {'name': 'ON', 'parameters': {'R': 5, 'C': 1.0}},
        ],
    },
    'grid': {
        'basis': 'example-model-v1',
        'units': {'L': 'mm', 'R': 'ohm', 'state': ''},
        'axes': {
            'L': {'mode': 'linear', 'start': 8, 'stop': 10, 'samples': 3},
            'R': {'mode': 'logarithmic', 'start': 1, 'stop': 100, 'samples': 3},
            'state': [0, 1],
        },
    },
}

_ENTRY = '''"""Plan cases offline. Use --export-project only for a licensed saved-result read."""
import argparse
import json
from pathlib import Path

from cst_automation.scaffold_sweep import prepare_sweep


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--summary", action="store_true", help="Print one line of JSON")
    source = parser.add_mutually_exclusive_group()
    source.add_argument("--manifest", type=Path, help="Compare an existing Touchstone manifest offline")
    source.add_argument("--export-project", type=Path, help="Absolute path of a saved .cst file")
    parser.add_argument("--port-count", type=int)
    parser.add_argument("--reference-ohm", type=float)
    parser.add_argument("--frequency-unit")
    args = parser.parse_args()
    root = Path(__file__).resolve().parent
    result = prepare_sweep(root, export_project=args.export_project, export_manifest=args.manifest,
                           port_count=args.port_count, reference_ohm=args.reference_ohm,
                           frequency_unit=args.frequency_unit)
    print(json.dumps(result, indent=None if args.summary else 2))
    if result.get("parameters_match") is False:
        raise SystemExit(2)
'''

_README = """# 离线扫参计划

安装 cst-automation 后，在本目录运行 `python sweep.py --summary`。每次在 output 下新建目录，
输出 sequences.json 和 cases.json。默认只生成配置和预期工况。所有模式均不提交求解。

在 sweep.json 中修改 units 和数值。无量纲参数填空字符串。states 每行同步设置全部参数，
对应一个独立单点序列。axes 按笛卡尔积展开，支持数值列表、linear 和 logarithmic。
samples 包含两个端点，对数轴要求正数，零值可放在离散列表里。每个参数只使用一种单位。
修改 basis 以标注工程、基线、端口、求解设置和提取规则的版本，脚本另对配置计算摘要。
原生配置前核对参数引用、单位、角点和工况数量，审阅后才可在所属会话逐个使用
configure_sweep，补入工程身份等字段，保留 replace_all=false。启动扫描须单独授权。
同拓扑多工况默认复用一个工程，检查所有启用序列后用同一 project_id 提交一次 solve，
sweep_config_job_id 取最后一份成功配置的 job_id，默认运行 CST 原生 Parameter Sweep。
受保护的工作流按原绑定逐点核验。

## 对账和 Touchstone 导出

1. 在许可宿主核实已保存工程的端口数和顺序、实参考阻抗与原生频率单位后，
   用 python sweep.py --export-project ABS.cst --port-count N --reference-ohm Z --frequency-unit GHz
   传入工程绝对路径和实际值。仅此选项调用 Result.export_touchstone_sweep，读取保存的结果，
   导出至本批新的 touchstone 子目录。不重归一化。保留端口映射和日志。
2. 已导出时可用 python sweep.py --manifest PATH/manifest.json 离线匹配。两种方式均输出
   matching.json。参数须与 units 同名同单位，只接受有限数值，相对容差 1e-12，零值精确匹配。
   正 Run ID 与工况须一一对应。缺失或额外工况返回退出码 2，重复或歧义会报错。
   匹配只核对参数。另查工程身份、各频率轴、完整复数矩阵、文件摘要和日志。
3. 复制 cases.json 到同目录，用原始回执补 receipts。以工况字符串为键，保存采集时的
   basis、status、run_id、artifact（本批相对路径）、artifact_sha256（原导出 sha256）
   和所需 metrics。完成项用 complete。在仓库运行
   python skills/cst-parameter-study/scripts/check_cases.py <清单路径>。
   退出码 2 表示有待复核项。该检查只核对记录、摘要和指定指标，不能证明收敛。
   回执缺失时先查原任务。重算前归档数据，同一参数组合可能复用 Run ID。
"""


def write_project(root: Path, template: str) -> None:
    """Populate a new project with editable inputs and a short entry point."""
    if template not in _TEMPLATES:
        raise ValueError('Unknown sweep template')
    config = _TEMPLATES[template]
    (root / 'output').mkdir()
    (root / 'sweep.json').write_text(json.dumps(config, indent=2) + '\n', encoding='utf-8')
    (root / 'sweep.py').write_text(_ENTRY, encoding='utf-8')
    (root / 'README.md').write_text(_README, encoding='utf-8')


def _sequences(config):
    if 'states' in config and 'axes' not in config:
        if not isinstance(config['states'], list) or not config['states']:
            raise ValueError('states must be a nonempty list')
        for row in config['states']:
            yield row['name'], {key: [value] for key, value in row['parameters'].items()}
    elif 'axes' in config and 'states' not in config:
        yield 'grid', config['axes']
    else:
        raise ValueError('Specify either states or axes')


def _values(axis):
    if isinstance(axis, list):
        values = axis
    else:
        sample = np.linspace if axis['mode'] == 'linear' else np.geomspace
        values = sample(axis['start'], axis['stop'], axis['samples']).tolist()
    if len(set(values)) != len(values) or not all(math.isfinite(v) for v in values):
        raise ValueError('Sweep axis has duplicate or nonfinite values')
    return values


def _case_id(units, values):
    def number(v):
        return str(int(v)) if v == int(v) else str(v)
    return ','.join(f'{name}={number(v)}{units[name]}' for name, v in zip(units, values))


def _unique_fields(items):
    fields = {}
    for key, value in items:
        if key in fields:
            raise ValueError(f'duplicate field: {key}')
        fields[key] = value
    return fields


def _near(axis, value):
    i = bisect_left(axis, value)
    return [x for x in axis[max(0, i-2):i+2] if math.isclose(x, value, rel_tol=1e-12)]


def _match_export(path, units, grids, out):
    data = json.loads(path.read_text(encoding='utf-8-sig'), object_pairs_hook=_unique_fields)
    rows = data.get('cases')
    if (data.get('schema_version') != 1 or data.get('status') != 'complete'
            or not isinstance(rows, list) or data.get('case_count') != len(rows)):
        raise ValueError('Expected a complete Touchstone sweep manifest')
    ordered = [[sorted(axis) for axis in grid] for grid in grids]
    seen, matched, extra = set(), {}, []
    for row in rows:
        run, params = row['run_id'], row['parameters']
        if type(run) is not int or run <= 0 or run in seen:
            raise ValueError('Expected unique positive Run IDs')
        seen.add(run)
        if (not isinstance(params, dict) or params.keys() != units.keys()
                or any(type(v) not in (float, int) or not math.isfinite(v) for v in params.values())):
            raise ValueError(f'Unsupported parameter mapping for Run ID {run}')
        candidates = (_case_id(units, values) for grid in ordered
                      for values in product(*(_near(axis, params[key]) for key, axis in zip(units, grid))))
        hits = list(islice(candidates, 2))
        if not hits:
            extra.append(run)
        elif len(hits) > 1 or hits[0] in matched:
            raise ValueError(f'Ambiguous or duplicate parameter match for Run ID {run}')
        else:
            matched[hits[0]] = run
    expected = json.loads((out / 'cases.json').read_text(encoding='utf-8'))['expected']
    missing = [key for key in expected if key not in matched]
    report = out / 'matching.json'
    status = dict(export_manifest=str(path.resolve()), parameters_match=not (missing or extra))
    detail = dict(status, matched=matched, missing=missing, extra_run_ids=extra)
    report.write_text(json.dumps(detail, indent=2) + '\n', encoding='utf-8')
    return dict(status, matching=str(report), matched_count=len(matched))


def prepare_sweep(root: Path, *, export_project=None, export_manifest=None,
                  port_count=None, reference_ohm=None, frequency_unit=None) -> dict:
    """Keep native descriptors for configuration and stream expanded IDs separately."""
    if export_project is not None:
        if (export_manifest is not None or not export_project.is_absolute()
                or export_project.suffix.lower() != '.cst' or not export_project.is_file()):
            raise ValueError('Use an absolute path to one saved .cst project')
        if (type(port_count) is not int or not 1 <= port_count <= 128
                or type(reference_ohm) not in (int, float) or not math.isfinite(reference_ohm)
                or reference_ohm <= 0 or frequency_unit not in FREQUENCY_UNITS):
            raise ValueError('Set valid --port-count, --reference-ohm and --frequency-unit for export')
    elif any(v is not None for v in (port_count, reference_ohm, frequency_unit)):
        raise ValueError('Export settings require --export-project')
    config = json.loads((root / 'sweep.json').read_text(encoding='utf-8-sig'),
                        object_pairs_hook=_unique_fields)
    if not isinstance(config['basis'], str) or not config['basis'].strip():
        raise ValueError('Set a nonempty basis identifying the input revision')
    units = config['units']
    if not isinstance(units, dict) or any(not isinstance(unit, str) or ',' in unit
                                         for unit in units.values()):
        raise ValueError('Provide a unit string without commas for every parameter')
    sequences, grids = [], []
    names, states = set(), set()
    for name, axes in _sequences(config):
        sweep_code(name, axes)  # Shared validation and budget before expansion.
        if axes.keys() != units.keys():
            raise ValueError('Sweep parameters must match the unit mapping')
        if name.casefold() in names:
            raise ValueError('duplicate sequence name')
        names.add(name.casefold())
        grid = [_values(axes[key]) for key in units]
        if 'states' in config:
            state = tuple(axis[0] for axis in grid)
            if state in states:
                raise ValueError('duplicate state parameters')
            states.add(state)
        sequences.append({'sequence_name': name, 'parameters': axes, 'replace_all': False})
        grids.append(grid)

    digest = hashlib.sha256(json.dumps(config, allow_nan=False).encode()).hexdigest()
    out = Path(tempfile.mkdtemp(prefix='sweep-', dir=str(root / 'output')))
    sequences_path = out / 'sequences.json'
    sequences_path.write_text(json.dumps(sequences, indent=2) + '\n', encoding='utf-8')
    manifest = out / 'cases.json'
    count = 0
    with manifest.open('x', encoding='utf-8') as handle:
        handle.write('{"basis":' + json.dumps(config['basis'] + ':' + digest))
        handle.write(', "receipts":{}, "expected":[\n')
        for grid in grids:
            for values in product(*grid):
                if count:
                    handle.write(',\n')
                handle.write(json.dumps(_case_id(units, values)))
                count += 1
        handle.write('\n]}\n')
    result = {'case_count': count, 'sequence_count': len(sequences),
              'manifest': str(manifest), 'sequences': str(sequences_path)}
    if export_project is not None:
        from cst_solver import Result
        Result(str(export_project)).export_touchstone_sweep(
            str(out / 'touchstone'), port_count=port_count, reference_ohm=reference_ohm,
            frequency_unit=frequency_unit, parameter_names=list(units))
        export_manifest = out / 'touchstone' / 'manifest.json'
    if export_manifest is not None:
        result.update(_match_export(export_manifest, units, grids, out))
    return result
