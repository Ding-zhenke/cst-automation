"""Offline Antenna Magus references and Professional sketches."""
import json
import math
import re
import sqlite3
from contextlib import closing
from html import escape
from pathlib import Path

__all__ = ['lookup_magus']

# Token substitution allows e.g. "印刷 端射", "矩形贴片" or "Yagi Uda".
_ALIASES = {
    '对数周期': 'log periodic', '圆极化': 'circular polarisation', '八木': 'yagi',
    '偶极子': 'dipole', '单极子': 'monopole', '端射': 'end fire', '喇叭': 'horn',
    '波导': 'waveguide', '微带': 'microstrip', '贴片': 'patch', '矩形': 'rectangular',
    '圆形': 'circular', '印刷': 'printed', '螺旋': 'helix', '平面螺旋': 'spiral',
    '蝴蝶结': 'bow tie', '缝隙': 'slot', '阵列': 'array', '抛物面': 'parabolic',
    '天线': 'antenna', '线性渐变槽': 'ltsa', '线性锥形槽': 'ltsa',
    '渐变槽': 'tapered slot', '微带馈电': 'microstrip fed', '反极性': 'antipodal',
    '反对跖': 'antipodal', '对跖': 'antipodal', '维瓦尔第': 'vivaldi', '透镜': 'lens', '反射面': 'reflector',
    '过渡': 'transition', '介质': 'dielectric', '平面': 'planar', '槽': 'slot',
}
_PNG = b'\x89PNG\r\n\x1a\n'


def _tokens(query):
    if not isinstance(query, str):
        raise ValueError('Expected an antenna name or tag')
    for cn in sorted(_ALIASES, key=len, reverse=True):
        query = query.replace(cn, ' ' + _ALIASES[cn] + ' ')
    words = re.findall(r'[^\W_]+', query.casefold().replace('endfire', 'end fire'))
    if query.strip() and not words:
        raise ValueError('Supply an antenna name or tag')
    return [w for w in words if w != 'antenna']


def _contains(tokens, words):
    return all(any(w.startswith(t) for w in words) for t in tokens)


def _accepts(tokens, title, tags):
    return _contains(tokens, _tokens(' '.join([title, *tags])))


def _database(database):
    if database is not None:
        return Path(database).expanduser().resolve()
    from cst_solver.environment import get_cst_paths
    root = get_cst_paths().install_path
    if not root:
        raise FileNotFoundError('Specify --database pointing to Examples/antennamagus.db')
    return Path(root).resolve() / 'Examples' / 'antennamagus.db'


def _values(db, key, tid):
    # Attribute names are internal constants. Parallel attachment lists are
    # stored in insertion order, independently of the reference's sketch order.
    rows = db.execute(f'SELECT value FROM attr_class_component_{key} WHERE tid=? ORDER BY rowid',
                      (tid,))
    return [row[0] for row in rows]


def _pictures(db, tid, sketches):
    names = _values(db, 'attach_filenames', tid)
    ids = _values(db, 'attach_ids', tid)
    if len(names) != len(ids) or len(set(names)) != len(names):
        raise ValueError(f'Inconsistent attachment index for component {tid}')
    index = dict(zip(names, ids))
    for sketch in sketches:
        rows = db.execute('''SELECT c.value FROM attr_class_component_content_data c
            JOIN attr_class_dbstorage_data_item_class_id d ON d.tid=c.tid
            WHERE d.value=?''', (index.get(sketch['name']),)).fetchall()
        yield rows[0][0] if len(rows) == 1 else None


def _local_picture(directory, name):
    path = (directory / name).resolve()
    if path.parent != directory or path.suffix.lower() != '.png':
        raise ValueError('Expected a PNG next to the reference JSON')
    return path.read_bytes() if path.is_file() else None


def _number(value, name, *, positive=False):
    try:
        n = float(value)
    except (ValueError, TypeError, OverflowError) as error:
        raise ValueError(f'Invalid number for {name}') from error
    if isinstance(value, bool) or not math.isfinite(n) or (positive and n <= 0):
        raise ValueError(f'Invalid number for {name}')
    return n


def _target(frequency, band):
    if band is None:
        if frequency is None:
            return None
        f = _number(frequency, 'frequency_ghz', positive=True)
        return f, f
    if frequency is not None or not isinstance(band, (tuple, list)) or len(band) != 2:
        raise ValueError('Specify either frequency_ghz or two band_ghz edges')
    lo, hi = (_number(n, 'band_ghz', positive=True) for n in band)
    if lo >= hi:
        raise ValueError('band_ghz requires increasing edges')
    return lo, hi


def _match(freq, reference, target, notes):
    """Return match kind, length multiplier, anchor and explicit range if available."""
    low, high = freq.get('frequency_minimum'), freq.get('frequency_maximum')
    bounds = [low, high] if low and high else None
    if bounds and low >= high:
        raise ValueError('Invalid source frequency range')
    if not target:
        return 'reference', 1., None, bounds
    lo, hi = target
    if bounds and low <= lo and hi <= high:
        return 'direct_band', 1., None, bounds
    centres = [k for k in freq if re.fullmatch(r'frequency_centre(_\d+)?', k)]
    if bounds:
        source, goal, anchor = low / 2 + high / 2, lo / 2 + hi / 2, 'band_midpoint'
    elif centres:
        goal = lo / 2 + hi / 2
        anchor = min(centres, key=lambda k: abs(math.log(freq[k]) - math.log(goal)))
        source = freq[anchor]
        if len(centres) > 1:
            notes.append('多频结构按最接近的中心频率对齐，其他中心频率随之变化。')
    elif reference in freq or len(freq) == 1:
        anchor = reference if reference in freq else next(iter(freq))
        source = freq[anchor]
        goal = hi if anchor == 'frequency_maximum' else lo
        if anchor in ('frequency_minimum', 'frequency_maximum'):
            notes.append('按单侧频率边界对齐，单频输入也按此边界解释。')
    else:
        notes.append('缺少数值参考频率，保留原图与参数，需补充频率后再估算。')
        return 'unanchored', None, None, bounds
    scale = _number(source / goal, 'length scale', positive=True)
    if lo != hi:
        if not bounds:
            notes.append('只有参考频点或单侧边界，完整目标频带覆盖情况未知。')
        elif low / scale > lo * (1 + 1e-12) or high / scale < hi * (1 - 1e-12):
            notes.append('参考相对带宽不足，等比缩放无法覆盖全部目标频带。')
    if math.isclose(scale, 1., rel_tol=1e-12):
        return 'direct_anchor', 1., anchor, bounds
    notes.append('按电磁相似原理给出几何初值。材料、层厚、线宽或加工限制改变后需复核匹配。')
    return 'scaled', scale, anchor, bounds


def _design(doc, target, fixed):
    if not isinstance(doc, dict) or not isinstance(doc.get('parameters'), list):
        raise ValueError('Expected reference parameters as a JSON array')
    notes, freq, params = [], {}, {}
    for item in doc['parameters']:
        name, kind = item['name'], item['unitType']
        if not isinstance(name, str) or not name or name in params or not isinstance(kind, str):
            raise ValueError('Each reference parameter needs a unique name and unitType')
        native = _number(item['value'], name, positive=kind == 'Frequency')
        if kind == 'Frequency':
            freq[name] = _number(native / 1e9, name, positive=True)
        unit, factor = {'Length': ('mm', 1000), 'Frequency': ('GHz', 1e-9),
                        'Angle': ('deg', 1), 'Impedance': ('Ω', 1)}.get(kind, (kind, 1))
        params[name] = dict(symbol=item.get('shortName', ''), description=item.get('description', ''),
                            unit_type=kind, unit=unit, original=_number(native * factor, name))
    mode, scale, anchor, bounds = _match(freq, doc.get('referenceValue'), target, notes)
    for name in fixed:
        if name not in params or params[name]['unit_type'] != 'Length':
            raise ValueError(f'Fixed dimension {name} must name a Length parameter')
    for name, param in params.items():
        kind, value = param['unit_type'], param['original']
        origin = 'source'
        if name in fixed:
            value, origin = _number(fixed[name], name, positive=True), 'fixed'
        elif mode == 'unanchored':
            value, origin = None, 'unknown'
        elif mode == 'scaled' and kind in ('Length', 'Frequency'):
            value = _number(value * scale if kind == 'Length' else value / scale, name)
            origin = 'estimated'
        param.update(candidate=value, origin=origin)
    if fixed:
        notes.append('已锁定指定尺寸。候选是修改后的初值，需复核馈电与材料。')
    return dict(match=mode, reference_ghz=freq, source_band_ghz=bounds, anchor=anchor,
                length_scale=scale, parameters=params, warnings=notes)


def _collect(db, ref, tokens, component_id, target, fixed, images):
    if db is None:
        doc = json.loads(ref.read_text(encoding='utf-8-sig'))
        records = [(None, doc['displayName'], doc)]
    else:
        records = db.execute('''SELECT t.tid,t.value,r.value FROM attr_class_component_title t
            LEFT JOIN attr_class_component_referenceparameters r ON t.tid=r.tid ORDER BY t.tid''')
    matches = []
    for tid, title, raw in records:
        if db is not None and (type(tid) is not int or tid <= 0):
            raise ValueError('Expected a positive integer database ID')
        if component_id is not None and tid != component_id:
            continue
        tags = _values(db, 'tags', tid) if db else raw.get('tags', [])
        if not _accepts(tokens, title, tags):
            continue
        if db is not None:
            doc = json.loads(raw) if raw else {'parameters': []}
        result = _design(doc, target, fixed)
        sketches = doc.get('sketches', [])
        if images is not None:
            pictures = (_pictures(db, tid, sketches) if db else
                        (_local_picture(ref.parent, s['name']) for s in sketches))
        else:
            pictures = [None] * len(sketches)
        views = []
        for pos, (sketch, data) in enumerate(zip(sketches, pictures), 1):
            view = dict(name=sketch['name'], description=sketch.get('description', ''))
            if images is not None:
                if isinstance(data, bytes) and data.startswith(_PNG):
                    view['file'] = f'{tid or "local"}-view-{pos}.png'
                    images[view['file']] = data
                else:
                    result['warnings'].append(f"缺少 PNG 结构图 {view['name']}")
            views.append(view)
        if not sketches:
            result['warnings'].append('该条目未列出结构图。')
        matches.append(dict(id=tid, title=title, tags=tags, sketches=views, **result))
    priority = ['direct_band', 'direct_anchor', 'reference', 'scaled', 'unanchored']
    return sorted(matches, key=lambda m: (priority.index(m['match']),
                                         abs(math.log(m['length_scale'] or 1))))


def _report(report):
    modes = dict(reference='库内参考', direct_band='频段包含目标', direct_anchor='参考频点一致',
                 scaled='尺缩预测', unanchored='待补参考频率')
    origins = dict(source='原值', estimated='尺缩', fixed='锁定', unknown='待定')
    def fmt(x):
        return '—' if x is None else f'{x:.8g}'
    def safe(x):
        return escape(str(x))
    html = ['''<!doctype html><html lang="zh"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Antenna Magus · 天线参考</title>
<style>body{font:16px/1.6 system-ui;margin:3% auto;max-width:1000px;padding:0 2%;color:#183753}
h2{border-top:2px solid #146882;padding-top:1em}figure{display:inline-block;margin:0 1% 1em;
width:46%;vertical-align:top}img{max-width:100%;max-height:300px}small,figcaption{color:#466073}
th,td{padding:.4em .6em;text-align:left;border-bottom:1px solid #ccdce3}
table{border-collapse:collapse;width:100%;font-variant-numeric:tabular-nums}th{background:#eaf4f8}
strong{color:#006f66}aside{color:#9c4113}
.catalog img{width:100%;height:240px;object-fit:contain}
.catalog figure{margin-top:1em;text-align:center}strong{display:block}
input{padding:.55em;width:min(90%,28em);font-size:1em}
nav{position:sticky;top:0;background:white;padding:.6em 0;border-bottom:1px solid #ccdce3}
@media(max-width:600px){figure{width:96%}section{overflow:auto}}</style>
<h1>Antenna Magus · 结构与参数</h1>''']
    target = report['target_ghz']
    if target:
        html.append('<p>目标频率　' + ' – '.join(map(fmt, dict.fromkeys(target))) + ' GHz</p>')
    if report['reference_count']:
        html.append('<small>原图按参考设计显示。候选参数尚未仿真。频率用 GHz，长度用 mm。</small>')
    html.append('<p>数据源　' + ' · '.join(safe(Path(s).name) for s in report['sources']) + '</p>')
    if report['catalog_count']:
        summary = f"专业版结构 {report['catalog_count']} 项"
        if report['reference_count']:
            summary += f"　参数参考 {report['reference_count']} 项（可能重叠）"
        html.append(f"<p>{summary}</p><small>专业版设计图展示结构和尺寸符号。频带、材料和尺寸值待核对。端射分类按结构名推断。</small>")
    if report['count'] > 1:
        html.append('''<nav><input type="search" placeholder="筛选结构名称或关键词，例如 LTSA" aria-label="筛选结构">
 <span id="total"></span></nav>''')
    if not report['matches']:
        html.append('<p>未找到对应结构，请更换检索词或提供本地参考。</p>')
    aliases = {k: _tokens(v) for k, v in _ALIASES.items() if k != '天线'}
    for m in report['matches']:
        catalog = m['match'] == 'catalog'
        keywords = ' '.join([m['title'], *m['tags']]).lower()
        words = _tokens(keywords)
        keywords += ' ' + ' '.join(k for k, v in aliases.items() if _contains(v, words))
        html.append(f'<section class="{m["match"]}" data-keywords="{safe(keywords)}">')
        if catalog:
            html.append(f"<h2>{safe(m['title'])}</h2><strong>专业版结构图</strong>")
        else:
            html.append(f"<h2>{m['id'] or '本地'}　{safe(m['title'])}</h2><strong>{modes[m['match']]}</strong>　"
                        f"长度倍率 {fmt(m['length_scale'])}　参考字段 {safe(m['anchor'] or '—')}")
        for note in m['warnings']:
            html.append(f'<aside>{safe(note)}</aside>')
        for view in m['sketches']:
            if 'file' in view:
                html.append(f'''<figure><a href="{view['file']}"><img loading="lazy" src="{view['file']}" alt="{safe(view['name'])}"></a>
<figcaption>{safe(view['description'])}</figcaption></figure>''')
        if catalog:
            html.append('</section>')
            continue
        html.append('<table><tr><th>参数 / 符号</th><th>单位</th><th>参考值</th><th>候选值</th><th>来源</th></tr>')
        for key, p in m['parameters'].items():
            html.append(f"""<tr><td>{safe(key)}　{safe(p['symbol'])}<br><small>{safe(p['description'])}</small></td>
<td>{safe(p['unit'])}</td><td>{fmt(p['original'])}</td><td>{fmt(p['candidate'])}</td>
<td>{origins[p['origin']]}</td></tr>""")
        html.append('</table></section>')
    if report['count'] > 1:
        html.append('''<script>
const field=document.querySelector('input'), rows=document.querySelectorAll('section');
function filterRows(){
 const terms=field.value.toLowerCase().trim().split(/ +/);
 let count=0;
 for(const row of rows){
  row.hidden=!terms.every(t=>row.dataset.keywords.includes(t));
  if(!row.hidden)count++;
 }
 document.getElementById('total').textContent=count+' / '+rows.length;
}
field.addEventListener('input',filterRows);filterRows();
</script>''')
    return '\n'.join(html) + '</html>'


def lookup_magus(query='', *, database=None, reference=None, component_id=None,
                 frequency_ghz=None, band_ghz=None, fixed_mm=None, output_dir=None, library='auto'):
    """Search local Magus titles/tags and return reference or estimated dimensions.

    Supply a database path or a local reference JSON with SI values and PNGs.
    Frequency input is a single GHz point or two GHz band edges. fixed_mm maps
    length parameter names to fixed mm values for one selected design.
    library selects 'auto', 'examples' or 'professional'. Catalog rows have only
    structure sketches. Output includes sketches, parameters.json and index.html.
    """
    target = _target(frequency_ghz, band_ghz)
    if library not in ('auto', 'professional', 'examples'):
        raise ValueError('Unknown Antenna Magus library')
    explicit = database is not None or reference is not None or component_id is not None
    if (library == 'professional' and explicit) or (library == 'examples' and reference is not None):
        raise ValueError('Conflicting library and reference selection')
    if reference is not None and (database is not None or component_id is not None):
        raise ValueError('Use reference separately from database and component_id')
    if component_id is not None and (type(component_id) is not int or component_id < 1):
        raise ValueError('Expected a positive integer component_id')
    if fixed_mm is not None and not isinstance(fixed_mm, dict):
        raise ValueError('Expected a mapping of dimension names to mm')
    if fixed_mm and reference is None and component_id is None:
        raise ValueError('Select one component_id or local reference before fixing dimensions')
    tokens = _tokens(query)
    path = Path(reference).expanduser().resolve() if reference is not None else _database(database)
    pro = path.parent.parent / 'AntennaMagus' / 'datastore-professional.dat'
    use_pro = not explicit and library != 'examples' and pro.is_file()
    if library == 'professional' and not use_pro:
        raise FileNotFoundError(f'Missing Professional catalog: {pro}')
    if not path.is_file() and not use_pro:
        raise FileNotFoundError(f'Missing antenna source: {path}')
    output = Path(output_dir).resolve() if output_dir is not None else None
    images = {} if output else None
    args = (path, tokens, component_id, target, fixed_mm or {}, images)
    sources, matches = [], []
    if reference is not None:
        sources.append(str(path))
        matches = _collect(None, *args)
    elif library != 'professional' and path.is_file():
        sources.append(str(path))
        with closing(sqlite3.connect(path.as_uri() + '?mode=ro', uri=True)) as db:
            db.execute('PRAGMA trusted_schema=OFF')
            matches = _collect(db, *args)
    reference_count = len(matches)
    if use_pro:
        from ._magus_sketches import professional
        sources.append(str(pro))
        delta = pro.with_name('delta-professional.dat')
        if delta.is_file():
            sources.append(str(delta))
        matches.extend(professional(pro.parent, lambda title, tags: _accepts(tokens, title, tags), images))
    result = dict(source=sources[0], sources=sources, query=query, target_ghz=list(target) if target else None,
                  matches=matches, count=len(matches), reference_count=reference_count,
                  catalog_count=len(matches)-reference_count)
    if output:
        result['report'] = str(output / 'index.html')
        content = json.dumps(result, ensure_ascii=False, indent=2, allow_nan=False)
        html = _report(result)
        output.mkdir(parents=True, exist_ok=False)
        for name, data in images.items():
            (output / name).write_bytes(data)
        (output / 'parameters.json').write_text(content, encoding='utf8')
        (output / 'index.html').write_text(html, encoding='utf8')
    return result
