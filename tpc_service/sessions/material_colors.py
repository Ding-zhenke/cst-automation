"""Plan display colors without mutating the reviewed request or material physics."""
import inspect
from cst_solver.material.materials import PRESET_COLORS, choose_color, color_hex


_FACTORIES = {'create_material_custom', 'create_material_tensor',
              'create_material_full_tensor', 'create_material_gyrotropic'}


def plan(calls, prior):
    from cst_solver import setup
    result, colors, missing = list(calls), {}, []
    for index, call in enumerate(calls):
        method = call['method']
        if method not in _FACTORIES and method not in ('new_material', 'change_material_color'):
            continue
        bound = inspect.signature(getattr(setup, method)).bind(
            None, *call.get('args', []), **call.get('kwargs', {}))
        values = bound.arguments
        name = values['name']
        if method == 'new_material':
            if name in PRESET_COLORS:
                colors[name] = PRESET_COLORS[name]
        elif method == 'change_material_color':
            key = (values.get('folder') + '/' if values.get('folder') else '') + name
            try:
                rgb = [float(values[channel]) for channel in 'rgb']
            except (ValueError, TypeError):
                continue  # Symbolic color expressions have no numeric preview.
            if all(0 <= v <= 1 for v in rgb):
                colors[key] = color_hex(rgb)
        elif values.get('color') is not None or values.get('colour') is not None:
            colors[name] = color_hex(values['color'] if values.get('color') is not None else values['colour'])
        else:
            missing.append((name, index, bound))
    used = set(prior.values()) | set(colors.values()) | set(PRESET_COLORS.values())
    for name, index, bound in sorted(missing):
        value = colors.get(name) or prior.get(name) or choose_color(name, used)
        colors[name] = value
        used.add(value)
        bound.arguments['color'] = value
        result[index] = dict(method=calls[index]['method'], args=list(bound.args[1:]), kwargs=bound.kwargs)
    return result, colors
