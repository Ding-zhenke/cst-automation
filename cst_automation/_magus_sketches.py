"""Read the installed Professional design sketches as inert vector geometry."""
import math
import re
import xml.etree.ElementTree as ET
from contextlib import ExitStack
from zipfile import ZipFile

_BASE = 'datastore-professional.dat'
_DELTA = 'delta-professional.dat'
_LIMIT = 2 * 1024 * 1024


def _number(text):
    n = float(text.removesuffix('px'))
    if not math.isfinite(n):
        raise ValueError('Invalid sketch coordinate')
    return n


def _tag(node):
    return node.tag.rsplit('}', 1)[-1]


def _shape(parent, node, depth=0):
    """Whitelist drawing primitives only. Never evaluate XAML, bindings or URIs."""
    if depth > 20:
        raise ValueError('Excessive nesting')
    kind = _tag(node)
    x = _number(node.get('Canvas.Left', '0'))
    y = _number(node.get('Canvas.Top', '0'))
    if kind in ('Canvas', 'Viewbox', 'Canvas.Resources'):
        group = ET.SubElement(parent, 'g', transform=f'translate({x} {y})')
        for child in node:
            _shape(group, child, depth + 1)
        return
    if kind == 'Path':
        data = node.get('Data', '')
        if not re.fullmatch(r'[Mm][MmLlCcSsQqTtAaHhVvZzEe0-9.,+\s-]+', data):
            raise ValueError('Invalid path')
        shape = ET.SubElement(parent, 'path', d=data, transform=f'translate({x} {y})')
        shape.set('fill-rule', 'evenodd')
    elif kind == 'Ellipse':
        rx = _number(node.attrib['Width']) / 2
        ry = _number(node.attrib['Height']) / 2
        shape = ET.SubElement(parent, 'ellipse', cx=str(x+rx), cy=str(y+ry), rx=str(rx), ry=str(ry))
    else:
        raise ValueError(f'Unsupported sketch element {kind}')
    for attr in ('Fill', 'Stroke'):
        color = node.get(attr)
        if color is None:
            continue
        if not re.fullmatch('#[a-fA-F0-9]{8}', color):
            raise ValueError('Invalid ARGB color')
        shape.set(attr.lower(), '#' + color[3:])
        if color[1:3].lower() != 'ff':
            shape.set(attr.lower() + '-opacity', str(int(color[1:3], 16) / 255))
    if 'Stroke' in node.attrib:
        width = _number(node.get('StrokeThickness', '1'))
        shape.set('stroke-width', str(width))
        cap = node.get('StrokeEndLineCap', 'Flat')
        shape.set('stroke-linecap', {'Flat': 'butt', 'Square': 'square', 'Round': 'round'}[cap])
        join = node.get('StrokeLineJoin', 'Miter')
        shape.set('stroke-linejoin', {'Miter': 'miter', 'Round': 'round', 'Bevel': 'bevel'}[join])
        shape.set('stroke-miterlimit', str(_number(node.get('StrokeMiterLimit', '10'))))
        if 'StrokeDashArray' in node.attrib:
            dash = node.get('StrokeDashArray').replace(',', ' ').split()
            shape.set('stroke-dasharray', ' '.join(str(width * _number(d)) for d in dash))
            shape.set('stroke-dashoffset', str(width * _number(node.get('StrokeDashOffset', '0'))))


def _svg(raw):
    text = raw.decode('utf-8-sig')
    if '<!' in text:
        raise ValueError('Unsupported XML declaration')
    root = ET.fromstring(text)
    width, height = (_number(root.attrib[k]) for k in ('Width', 'Height'))
    if min(width, height) <= 0 or _tag(root) not in ('Canvas', 'Viewbox'):
        raise ValueError('Invalid canvas')
    svg = ET.Element('svg', xmlns='http://www.w3.org/2000/svg', fill='none',
                     viewBox=f'0 0 {width} {height}')
    _shape(svg, root)
    if len(svg.findall('.//path')) + len(svg.findall('.//ellipse')) == 0:
        raise ValueError('Empty sketch')
    return ET.tostring(svg, encoding='utf-8')


def _labels(key):
    title = key.replace('_', ' ')
    tags = []
    name = title.lower()
    if 'ms-fed' in name:
        tags.append('microstrip fed')
    if 'linear tapered slot' in name:
        tags.append('LTSA linearly tapered slot')
    if re.search(r'log.periodic dipole|lpda', name):
        tags.append('LPDA log periodic dipole')
    # Selection hints only, not vendor radiation or frequency classifications.
    if re.search(r'vivaldi|linear tapered slot|yagi|log.periodic dipole|lpda', name):
        tags.append('end fire')
    return title, tags


def professional(directory, accepts, images):
    """Overlay the optional update by member name. Use generated filenames only."""
    members = {}
    rows = []
    with ExitStack() as stack:
        for filename in (_BASE, _DELTA):
            path = directory / filename
            if filename == _DELTA and not path.exists():
                continue
            archive = stack.enter_context(ZipFile(path))
            for item in archive.infolist():
                parts = item.filename.split('/')
                if len(parts) < 3 or parts[0] != 'Antennas' or parts[1] in ('', '.', '..'):
                    continue
                key = parts[1]
                if parts[2:] == ['AntennaModule.dll']:
                    members.setdefault(key, {})
                if (len(parts) == 4 and parts[2] == 'DesignSketches'
                        and parts[3].lower().endswith('.xaml') and '\\' not in item.filename):
                    members.setdefault(key, {})[parts[3]] = (filename, archive, item)
        if not members:
            raise ValueError('No Professional antenna entries found')
        for index, key in enumerate(sorted(members, key=str.casefold), 1):
            title, tags = _labels(key)
            if not accepts(title, tags):
                continue
            views, warnings = [], []
            for pos, (name, (pack, archive, item)) in enumerate(members[key].items(), 1):
                view = dict(name=name, description=name[:-5].replace('_', ' '), archive=pack)
                views.append(view)
                if item.flag_bits & 1 or item.file_size > _LIMIT:
                    warnings.append(f'跳过受保护或过大的图纸 {name}')
                elif images is not None:
                    try:
                        data = _svg(archive.read(item))
                    except (ValueError, KeyError, ET.ParseError, OverflowError) as exc:
                        warnings.append(f'图纸转换失败 {name} ({exc})')
                    else:
                        view['file'] = f'pro-{index:03d}-{pos}.svg'
                        images[view['file']] = data
            if not views:
                warnings.append('未列出设计图。')
            rows.append(dict(id=None, catalog_key=key, title=title, tags=tags,
                             match='catalog', reference_ghz={}, source_band_ghz=None,
                             anchor=None, length_scale=None, parameters={}, sketches=views,
                             warnings=warnings))
    return rows
