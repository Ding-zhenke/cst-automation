"""Expose native self-EM reference pins before wiring; no solve or mode inference."""
import copy
from pathlib import Path

from cst_automation.circuit_port_references import validate_request
from .adapter import CircuitError

SELF_TYPES = frozenset(('cstmws', 'cst microwave studio', 'cst microwave studio schematic block'))


def expose_em_port_references(api, block_name, *, expected_pins, allow_layout_reset=False):
    validate_request(block_name, expected_pins=expected_pins, allow_layout_reset=allow_layout_reset)
    project = Path(api.app.cst_file.filename()).resolve()
    if not project.is_file():
        raise CircuitError('circuit_unavailable', 'A saved same-project EM source is required')
    attempted = False
    before = None
    after = None

    def observe():
        snapshot = api.inspect()
        if any(row.get('field') == 'nets' for row in snapshot.get('unknown', [])):
            raise ValueError('Complete native net readback required')
        matches = [b for b in snapshot['blocks'] if b['name'] == block_name]
        if len(matches) != 1:
            raise ValueError('Existing unique self-EM block required')
        block = matches[0]
        files = block.get('files')
        if (str(block.get('type', '')).lower() not in SELF_TYPES
                or not isinstance(files, list) or len(files) != 1
                or not Path(files[0]).is_absolute() or Path(files[0]).resolve() != project):
            raise ValueError('Block must reference this exact saved project')
        pins = block.get('pins')
        if (not isinstance(pins, list) or not pins
                or any(not isinstance(p, dict) or not isinstance(p.get('pin_name'), str)
                       or type(p.get('pin_index')) is not int or p['pin_index'] < 0 for p in pins)):
            raise ValueError('Complete native pin readback required')
        nets = snapshot.get('nets')
        if not isinstance(nets, list):
            raise ValueError('Complete native net readback required')
        for net in nets:
            if not isinstance(net, dict) or not isinstance(net.get('subnets'), list):
                raise ValueError('Complete native subnet membership required')
            for subnet in net['subnets']:
                if not isinstance(subnet, (list, tuple)) or any(
                        not isinstance(p, (list, tuple)) or len(p) != 3 for p in subnet):
                    raise ValueError('Complete native subnet membership required')
        obj = api.adapter.select('Block', block_name)
        if not obj.DoesExist():
            raise ValueError('Native self-EM block disappeared')
        differential = obj.GetDifferentialPorts()
        nports, npins, nonref = obj.GetNumberOfPorts(), obj.GetNumberOfPins(), obj.GetNumberOfNonReferencePorts()
        if (type(differential) is not bool or any(type(n) is not int or n < 1 for n in (nports, npins, nonref))
                or npins != len(pins) or nonref > nports):
            raise ValueError('Native port/reference counts or differential state unavailable')
        connected = [obj.IsPinConnected(i) for i in range(npins)]
        if any(type(value) is not bool for value in connected):
            raise ValueError('Native pin connectivity unavailable')
        return obj, {'differential': differential, 'pins': copy.deepcopy(pins),
                     'port_count': nports, 'nonreference_port_count': nonref,
                     'connected': connected, 'nets': copy.deepcopy(nets),
                     'source_project': str(project)}

    try:
        obj, before = observe()
        if [pin['pin_name'] for pin in before['pins']] != expected_pins:
            raise ValueError('Native pins changed since the reviewed request')
        if not before['differential']:
            if not allow_layout_reset:
                raise ValueError('SetDifferentialPorts resets pin names/layout; allow_layout_reset=True is required')
            target_in_nets = any(str(p[0]).lower() == 'block' and p[1] == block_name
                                 for net in before['nets'] for subnet in net['subnets'] for p in subnet)
            if any(before['connected']) or target_in_nets:
                raise ValueError('Expose reference pins before connecting the self-EM block')
            # Official Block object: this command takes effect immediately, with
            # no ApplyPinLayout call; it overwrites custom pin names and layout.
            attempted = True
            obj.SetDifferentialPorts(True)
        _, after = observe()
        if (after['differential'] is not True or after['port_count'] <= after['nonreference_port_count']
                or after['nonreference_port_count'] != before['nonreference_port_count']
                or after['nets'] != before['nets'] or (attempted and any(after['connected']))
                or (not attempted and after != before)):
            raise ValueError('Native reference-pin readback or preserved topology differs')
    except Exception as exc:
        raise CircuitError('circuit_build_partial' if attempted else 'circuit_topology_invalid', str(exc),
                           stage='expose_em_port_references', block_name=block_name,
                           attempted=attempted, before=before, after=after, solver_verified=False) from exc
    return {'block_name': block_name, 'changed': attempted, 'before': before, 'after': after,
            'pin_layout_reset': attempted, 'reference_pins_exposed': True,
            'native_pin_readback_verified': True, 'em_port_mapping_verified': False,
            'saved_reopen_verified': False, 'solver_verified': False}

