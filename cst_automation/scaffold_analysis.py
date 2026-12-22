"""Generate a runnable multi-case CSV analysis with dependency-free SVG output."""

import csv
import hashlib
from html import escape
import io
import json
import math
from pathlib import Path
import tempfile

from cst_automation.analysis import to_db
from cst_automation.recipes import analyze_s_parameter_file


_CONFIG = {
    'threshold_db': -10,
    'criterion': 'below',
    'band': None,
    'max_gap_ghz': None,
    'resonance_kind': None,
    'min_prominence_db': 0.0,
    'cases': [
        {'name': 'Example A', 'csv': 'example_a.csv', 'metric': 'S11_dB'},
        {'name': 'Example B', 'csv': 'example_b.csv', 'metric': 'S11',
         'real': 'S11_re', 'imag': 'S11_im'},
    ],
}

_ENTRY = '''"""Analyze the CSV files selected in analysis.json."""
import argparse
import json
from pathlib import Path

from cst_automation.scaffold_analysis import analyze_cases


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--summary", action="store_true", help="Print one line of JSON")
    args = parser.parse_args()
    root = Path(__file__).resolve().parent
    config = json.loads((root / "analysis.json").read_text(encoding="utf-8-sig"))
    result = analyze_cases(root, **config)
    print(json.dumps(result, indent=None if args.summary else 2))
'''

_README = """# 多工况 S 参数分析

安装 cst-automation 后，在本目录运行 `python analyze.py --summary`。
示例 CSV 是合成数据，仅演示输入格式。用实际文件替换 analysis.json 中的 cases，
每项指定唯一名称、相对本目录或绝对 CSV 路径及 metric。频率首列 freq_GHz 严格递增。
同图比较前核对物理量、端口顺序、归一化和参考面。

- 幅值文件使用准确的 metric 列名。列名含 dB 或存在负数时按 dB 读取，其余按线性幅值读取。
- 复数文件另指定 real 和 imag 两个不同列名，表示线性实部和虚部。
  将模转为 dB，零幅度记为 -300 dB。phase.csv 保存主值相位（度），零幅度处留空。
- threshold_db 配合 below（小于等于）或 above（大于等于）。band 可填 GHz 上下限数组，
  max_gap_ghz 控制采样断点。按连续合格采样点计算各段带宽，不作插值。总带宽是分段之和。
- resonance_kind 可填 min（谷）、max（峰）或 null（关闭）。min_prominence_db 指相邻三点
  极值的最低显著度，单位 dB。频率精度受采样间隔限制。

每次运行生成新的 output 子目录。summary.json 汇总原文件路径与 SHA-256、各工况带宽、
相位文件及 JSON/CSV/HTML 报告路径。复数工况的报告源为同批转换后的幅值 CSV。
curves.svg 比较全频范围的幅值，band 只限制指标计算。离线报告不验证求解状态和收敛。
"""


def write_project(root: Path, template: str) -> None:
    if template != 'sparameter':
        raise ValueError('Unknown analysis template')
    (root / 'output').mkdir()
    (root / 'analysis.json').write_text(json.dumps(_CONFIG, indent=2) + '\n', encoding='utf-8')
    (root / 'analyze.py').write_text(_ENTRY, encoding='utf-8')
    (root / 'README.md').write_text(_README, encoding='utf-8')
    (root / 'example_a.csv').write_text(
        'freq_GHz,S11_dB\n8,-6\n9,-12\n10,-15\n11,-9\n12,-5\n', encoding='utf-8')
    (root / 'example_b.csv').write_text(
        'freq_GHz,S11_re,S11_im\n8,0,0.5\n9,0.4,0\n10,0.2,-0.1\n11,-0.1,0.2\n12,0.4,0\n',
        encoding='utf-8')


def _complex_csv(source, folder, metric, real, imag):
    """Use the signed components directly, never the magnitude CSV heuristics."""
    data = source.read_bytes()
    rows = csv.reader(io.StringIO(data.decode('utf-8-sig')))
    header = next(rows, [])
    if (not header or header[0] != 'freq_GHz' or real == imag
            or header[1:].count(real) != 1 or header[1:].count(imag) != 1):
        raise ValueError('Complex CSV needs freq_GHz and distinct real and imag columns')
    re_index, im_index = header.index(real), header.index(imag)
    magnitude, phase = folder / 'magnitude.csv', folder / 'phase.csv'
    with magnitude.open('x', newline='', encoding='utf-8') as mag, \
            phase.open('x', newline='', encoding='utf-8') as angle:
        db, degrees = csv.writer(mag), csv.writer(angle)
        db.writerow(['freq_GHz', metric])
        degrees.writerow(['freq_GHz', 'phase_deg'])
        for row in rows:
            if len(row) != len(header):
                raise ValueError('Complex CSV row width differs from the header')
            value = complex(float(row[re_index]), float(row[im_index]))
            if not math.isfinite(abs(value)):
                raise ValueError('Complex samples must be finite')
            db.writerow([row[0], to_db([value])[0]])
            degrees.writerow([row[0], math.degrees(math.atan2(value.imag, value.real)) if value else None])
    return magnitude, str(phase), {'path': str(source), 'sha256': hashlib.sha256(data).hexdigest()}


def _segments(points, max_gap_ghz):
    start = 0
    if max_gap_ghz is not None:
        for i in range(1, len(points)):
            if points[i][0] - points[i-1][0] > max_gap_ghz:
                yield points[start:i]
                start = i
    yield points[start:]


def _plot(path, curves, threshold, max_gap_ghz):
    """Draw all sampled traces against the same GHz and dB axes."""
    left = min(points[0][0] for _, points in curves)
    right = max(points[-1][0] for _, points in curves)
    lo = min(threshold, *(min(y for _, y in points) for _, points in curves))
    hi = max(threshold, *(max(y for _, y in points) for _, points in curves))
    if left == right:
        left, right = left - .5, right + .5
    lo, hi = lo - 1, hi + 1

    def y_pos(y):
        return 340 - 290 * (y - lo) / (hi - lo)

    height = 420 + 24 * len(curves)
    svg = [f'<svg xmlns="http://www.w3.org/2000/svg" width="900" height="{height}" viewBox="0 0 900 {height}" '
           'font-family="sans-serif" font-size="14" fill="#233b50">',
           '<rect width="100%" height="100%" fill="white"/>',
           '<text x="85" y="28" font-size="18">Magnitude (dB)</text>',
           '<path d="M630 23h36" stroke="#253e50" stroke-dasharray="6 4"/>',
           f'<text x="675" y="28">Threshold {threshold:g} dB</text>',
           '<text x="470" y="390" text-anchor="middle">Frequency (GHz)</text>']
    for i in range(6):
        x, y = 85 + 154 * i, 340 - 58 * i
        svg.extend([f'<path stroke="#dae3ec" d="M85 {y}H855 M{x} 50V340"/>',
                    f'<text x="73" y="{y+5}" text-anchor="end">{lo+(hi-lo)*i/5:.5g}</text>',
                    f'<text x="{x}" y="363" text-anchor="middle">{left+(right-left)*i/5:.6g}</text>'])
    svg.append(f'<path d="M85 {y_pos(threshold)}H855" stroke="#253e50" stroke-dasharray="6 4"/>')
    for index, (name, points) in enumerate(curves):
        color = f'hsl({(index * 137 + 203) % 360},75%,36%)'
        for segment in _segments(points, max_gap_ghz):
            coords = ' '.join(f'{85 + 770 * (x-left)/(right-left):.3f},{y_pos(y):.3f}'
                              for x, y in segment)
            if len(segment) == 1:
                x, y = coords.split(',')
                svg.append(f'<circle cx="{x}" cy="{y}" r="3" fill="{color}"/>')
            else:
                svg.append(f'<polyline points="{coords}" fill="none" stroke="{color}" stroke-width="2.5"/>')
        svg.append(f'<text x="85" y="{420 + index*24}" fill="{color}">{escape(name)}</text>')
    path.write_text('\n'.join(svg + ['</svg>']), encoding='utf-8')


def analyze_cases(root: Path, *, cases, threshold_db, criterion, band=None, max_gap_ghz=None,
                  resonance_kind=None, min_prominence_db=0.0):
    """Keep each run and its source identities together, even on repeated use."""
    names = [case['name'] for case in cases]
    if (not names or any(not isinstance(n, str) or not n.strip() for n in names)
            or len(set(names)) != len(names)):
        raise ValueError('Provide unique nonempty case names')
    out = Path(tempfile.mkdtemp(prefix='analysis-', dir=str(root / 'output')))
    results, curves = [], []
    for index, case in enumerate(cases, 1):
        folder = out / f'case-{index}'
        folder.mkdir()
        path = (root / case['csv']).resolve()
        metric = case['metric']
        phase = source = None
        if 'real' in case or 'imag' in case:
            metric = metric + '_dB'
            path, phase, source = _complex_csv(path, folder, metric, case['real'], case['imag'])
        report = analyze_s_parameter_file(
            str(path), output_dir=str(folder), title=case['name'], metric=metric,
            threshold_db=threshold_db, criterion=criterion, band=band, max_gap_ghz=max_gap_ghz,
            resonance_kind=resonance_kind, min_prominence_db=min_prominence_db)
        exported = next(item['path'] for item in report['artifacts'] if item['kind'] == 'csv')
        with open(exported, newline='', encoding='utf-8-sig') as handle:
            points = [(float(row['freq_GHz']), float(row[metric])) for row in csv.DictReader(handle)]
        curves.append((f"{case['name']} · {metric}", points))
        results.append({**report, 'input': case, 'name': case['name'], 'source': source or report['source'],
                        'phase_csv': phase})
    plot, summary = out / 'curves.svg', out / 'summary.json'
    _plot(plot, curves, threshold_db, max_gap_ghz)
    data = {'cases': results, 'plot': str(plot), 'threshold_db': threshold_db,
            'criterion': criterion, 'band': band, 'max_gap_ghz': max_gap_ghz,
            'resonance_kind': resonance_kind, 'min_prominence_db': min_prominence_db}
    summary.write_text(json.dumps(data, indent=2, allow_nan=False) + '\n', encoding='utf-8')
    return {'case_count': len(results), 'plot': str(plot), 'summary': str(summary)}
