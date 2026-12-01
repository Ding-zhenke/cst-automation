"""SDK-free request for exposing a self-EM block's reference terminals."""
CAPABILITY = 'circuit-em-port-references-v1'
OPERATION = 'expose_em_port_references'


def validate_request(block_name, *, expected_pins, allow_layout_reset=False):
    def name(value):
        return (isinstance(value, str) and bool(value.strip()) and len(value) <= 512
                and not any(c in value for c in '\r\n\x00'))
    if not name(block_name):
        raise ValueError('Explicit existing self-EM block name required')
    if (not isinstance(expected_pins, list) or not 1 <= len(expected_pins) <= 4096
            or not all(name(pin) for pin in expected_pins)
            or len(set(expected_pins)) != len(expected_pins)):
        raise ValueError('Explicit unique ordered native pin names required')
    if type(allow_layout_reset) is not bool:
        raise ValueError('allow_layout_reset must be boolean')

