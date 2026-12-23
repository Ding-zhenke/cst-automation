"""CST 2026 VBA Solid, Units and STL.WriteCAD. No history or solver operations."""
import json
import math
import os

from cst_solver.native import execute_vba
from .native import file_digest

MM = {'m': 1000., 'cm': 10., 'mm': 1., 'um': .001, 'nm': .000001,
      'in': 25.4, 'mil': .0254, 'ft': 304.8}


def export_code(folder):
    root = str(folder).replace('"', '""')
    return fr'''Sub Main
Dim i As Long, n As Long, f As Integer
Dim s As String, mat As String, comp As String, leaf As String
Dim a As Double, b As Double, c As Double, d As Double, e As Double, g As Double
n = Solid.GetNumberOfShapes
f = FreeFile
Open "{root}\inventory.txt" For Output As #f
Print #f, Units.GetGeometryUnit & vbTab & CStr(n)
For i = 0 To n-1
    s = Solid.GetNameOfShapeFromIndex(i)
    mat = Solid.GetMaterialNameForShape(s)
    comp = Left(s, InStr(s, ":")-1)
    leaf = Mid(s, Len(comp)+2)
    If Not Solid.GetLooseBoundingBoxOfShape(s,a,b,c,d,e,g) Then Exit For
    Print #f, s & vbTab & mat & vbTab & CStr(a) & vbTab & CStr(b) & vbTab & CStr(c) & vbTab & CStr(d) & vbTab & CStr(e) & vbTab & CStr(g)
    If Not SelectTreeItem("Components\" & Replace(comp,"/","\") & "\" & leaf) Then Exit For
    With STL
        .Reset
        .FileName "{root}\" & CStr(i) & ".stl"
        .Name leaf
        .Component comp
        .ExportFromActiveCoordinateSystem False
        .ExportFileUnits "mm"
        .WriteCAD
    End With
Next i
SelectTreeItem "Components"
Close #f
End Sub'''


def inventory(folder):
    data = (folder / 'inventory.txt').read_bytes()
    try:
        lines = data.decode('utf-8-sig').splitlines()
    except UnicodeDecodeError:
        lines = data.decode('mbcs' if os.name == 'nt' else 'ascii').splitlines()
    unit, count = lines[0].split('\t')
    unit = unit.strip().lower().replace('µ', 'u')
    if unit not in MM or len(lines) - 1 != int(count) or not int(count):
        raise ValueError(f'Incomplete CST inventory or unknown unit: {lines[0]} ({len(lines)-1} rows)')
    parts, seen = [], set()
    for i, line in enumerate(lines[1:]):
        name, material, *values = line.split('\t')
        bounds = [float(v.replace(',', '.')) * MM[unit] for v in values]
        path = folder / f'{i}.stl'
        if (name in seen or ':' not in name or not material or len(bounds) != 6
                or not all(map(math.isfinite, bounds))
                or any(lo > hi for lo, hi in zip(bounds[::2], bounds[1::2]))
                or not path.is_file() or path.stat().st_size <= 84):
            raise ValueError(f'Invalid CST shape or missing STL at {i}: {name}')
        seen.add(name)
        parts.append(dict(name=name, material=material, loose_mm=bounds, file=path.name,
                          bytes=path.stat().st_size, sha256=file_digest(path)))
    return dict(schema='cst-solids-v1', source_unit=unit, unit='mm', parts=parts)


def export_solids(handle, folder):
    execute_vba(handle, export_code(folder), target='model3d', timeout=1800)
    path = folder / 'manifest.json'
    path.write_text(json.dumps(inventory(folder), ensure_ascii=False, indent=2), encoding='utf-8')
    return path
