"""Offline review of the expressions supplied to CST model API calls."""
import inspect

from cst_solver.expressions import CstExpressionError, KNOWN_CONSTANTS, parse_expression


# Only design fields. Names, solver controls, object IDs, counts, axis directions
# and the initial numeric values of parameters are intentionally excluded.
_FIELDS = {
    method: fields.split()
    for methods, fields in (
        ("set_frequency_range freq_limit", "fmin fmax"),
        ("square create_brick", "xmin xmax ymin ymax zmin zmax"),
        ("cylinder create_cylinder", "center r h"),
        ("create_sphere create_circle", "center radius"),
        ("create_cone", "center bottom_radius top_radius height"),
        ("create_torus", "center major_radius minor_radius"),
        ("create_elliptical_cylinder", "center x_radius y_radius height"),
        ("triangle hexagon create_triangular_prism create_hexagonal_prism", "a h center theta"),
        ("create_wire", "start_point end_point radius"),
        ("polyline create_polygon", "data"),
        ("create_polygon_sheet", "points z"),
        ("create_polygon_prism cut_polygon", "points thickness z"),
        ("trace_curve", "height weight"),
        ("rotate_face rotation_face", "angle"),
        ("create_polygon_3d create_spline", "points"),
        ("create_rectangle_curve", "x1 y1 x2 y2"),
        ("create_line set_edge", "x1 y1 z1 x2 y2 z2"),
        ("arc create_arc", "center p angle"),
        ("ellipse create_ellipse", "a b center"),
        ("extrude extrude_curve", "thickness"),
        ("extrude_face", "height"),
        ("blend_edge", "r"),
        ("translate translate_wcs", "vector"),
        ("rotation rotate rotate_port", "center angle"),
        ("mirror", "center"),
        ("scale", "center factor"),
        ("set_wcs_basis", "origin"),
        ("set_wcs_origin", "point"),
        ("create_waveguide_port_free", "xrange yrange zrange reference_plane_distance"),
        ("create_discrete_port create_point_lumped_element create_lumped_element", "p1 p2"),
    )
    for method in methods.split()
}


def _scalars(field, value):
    if isinstance(value, (list, tuple)):
        for index, item in enumerate(value):
            yield from _scalars(f"{field}[{index}]", item)
    elif value is not None:
        yield field, value


def _reason(value, known, *, band, unquoted):
    text = str(value).strip()
    try:
        if not band and float(text) == 0:
            return None
    except ValueError:
        pass
    try:
        names, _, calls = parse_expression(text)
    except (CstExpressionError, RecursionError):
        return "unparsed_expression"
    refs = {name.casefold() for name, is_call in zip(names, calls) if not is_call}
    refs -= KNOWN_CONSTANTS.difference(known or ())
    if not refs:
        return "fixed_band" if band else "fixed_geometry"
    if known is not None and not refs <= known:
        return "unknown_parameter"
    if unquoted:
        return "use_parameterized_ranges"
    return None


def review_parameterization(calls, parameters=None):
    """Return field-level findings, without evaluating or changing the batch.

    Supply an iterable of existing project parameter names for reference checks.
    Without it, names are assumed to exist. A geometric zero often denotes a
    datum. A zero model-band endpoint still needs an explicit design decision.
    """
    from cst_solver import setup

    known = None if parameters is None else {name.casefold() for name in parameters}
    findings = []
    signatures = {}
    for index, call in enumerate(calls):
        method = call["method"]
        if method not in _FIELDS and method != "para":
            continue
        if method not in signatures:
            signatures[method] = inspect.signature(getattr(setup, method))
        values = signatures[method].bind(
            None, *call.get("args", []), **call.get("kwargs", {})).arguments
        if method == "para":
            if known is not None:
                known.add(values["name"].casefold())
            continue
        for key in _FIELDS[method]:
            for field, value in _scalars(key, values.get(key)):
                reason = _reason(value, known, band=key in ("fmin", "fmax"),
                                 unquoted=key in ("xrange", "yrange", "zrange")
                                 and not values.get("parameterized_ranges", True))
                if reason:
                    findings.append(dict(call_index=index, method=method, field=field,
                                         value=value, reason=reason))
    return findings
