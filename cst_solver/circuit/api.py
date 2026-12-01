"""Public circuit facade, independent of SDK loading until an operation runs."""
from cst_automation.circuit_schema import validate_circuit_spec, BLOCK_TYPES, spec_digest
from .adapter import NativeAdapter, CircuitError


class CircuitAPI:
    def __init__(self, app, *, adapter=None):
        self.app = app
        self._adapter = adapter
        self._spec = None

    @property
    def adapter(self):
        if self._adapter is None:
            self._adapter = NativeAdapter(self.app)
        return self._adapter

    def capabilities(self, *, probe="static"):
        from .capabilities import circuit_capabilities
        return circuit_capabilities(probe=probe, app=self.app if probe == "live" else None)

    def inspect(self):
        return self.adapter.inspect()

    def disable_tasks(self, tasks, *, confirm_idle, review_note):
        """Disable existing sweep/HB tasks only; caller owns idle review and saving."""
        from cst_automation.task_disable import normalize, OPERATION
        from .task_disable import disable_tasks
        normalize(dict(operation=OPERATION, tasks=tasks, confirm_idle=confirm_idle, review_note=review_note))
        self._spec = None
        return disable_tasks(self.adapter.schematic, tasks, confirm_idle=confirm_idle, review_note=review_note)

    def register_python_result_template(self, parent_task, hb_task, post_task, template_source, *,
                                        result_name, template_name, group, result_type, settings,
                                        eval_type='single_run', create=False, conflict='error', expected_registration_sha256=None):
        """Register embedded configuration and verify native archive persistence; never solve."""
        from .template_registration import register_python_result_template
        self._spec = None
        try:
            return register_python_result_template(self.app, parent_task, hb_task, post_task,
                template_source, result_name=result_name, template_name=template_name, group=group,
                result_type=result_type, settings=settings, eval_type=eval_type, create=create, conflict=conflict,
                expected_registration_sha256=expected_registration_sha256)
        finally:
            self._adapter = None  # Native reopen invalidates the old schematic handle.

    def list_block_types(self):
        return [{"type": name, "evidence": "documented_offline_adapter", "live_verified": False} for name in BLOCK_TYPES]

    def list_pins(self, block_name):
        block = next((b for b in self.inspect()["blocks"] if b["name"] == block_name), None)
        if block is None or block.get("pins") is None:
            raise CircuitError("circuit_topology_invalid", "Block pins unavailable", block_name=block_name)
        return block["pins"]

    def expose_em_port_references(self, block_name, *, expected_pins, allow_layout_reset=False):
        """Expose self-EM reference terminals before wiring; caller owns saving.

        expected_pins is the current ordered list of native pin_name values.
        Enabling resets custom pin names/layout and requires allow_layout_reset.
        This does not infer a 3D port/mode/polarity map or run a solver.
        """
        from .port_references import expose_em_port_references
        self._spec = None
        return expose_em_port_references(self, block_name, expected_pins=expected_pins,
                                         allow_layout_reset=allow_layout_reset)

    def apply(self, spec, *, conflict="error"):
        if conflict != "error":
            raise CircuitError("circuit_spec_invalid", "Only conflict='error' is supported")
        data = validate_circuit_spec(spec, defer_references=True)
        before = self.inspect()
        if data["parameters"]:
            existing_parameters = before.get("parameters")
            if existing_parameters is None:
                raise CircuitError("circuit_unavailable", "Parameter names could not be read; refusing parameter writes")
            if set(data["parameters"]) & set(existing_parameters):
                raise CircuitError("circuit_topology_invalid", "Parameter name conflict; no existing parameter overwritten")
        for group in ("blocks", "external_ports", "probes", "tasks", "nets"):
            existing = {obj["name"] for obj in before[group]}
            if any(obj["name"] in existing for obj in data[group]):
                raise CircuitError("circuit_topology_invalid", f"{group} name conflict")
        data = validate_circuit_spec(data, existing=before)
        self._spec = None
        try:
            position_readback = self.adapter.apply(data)
            after = self.inspect()
        except Exception as exc:
            raise CircuitError("circuit_build_partial", f"Circuit write/readback failed: {exc}", stage="apply", spec_digest=spec_digest(data)) from exc
        self._spec = data
        return {"applied": True, "spec_digest": spec_digest(data), "readback": after,
                "position_readback": position_readback,
                "readback_verified": False, "solver_verified": False, "evidence": "configuration_readback_not_live_acceptance"}

    def set_position(self, kind, name, position, *, coordinate_space='cst'):
        """Move one existing schematic object; return native grid-snapped position."""
        import math
        if coordinate_space not in ('cst', 'native'):
            raise CircuitError('circuit_spec_invalid', "coordinate_space must be 'cst' or 'native'")
        if (kind not in ('Block', 'ExternalPort') or not isinstance(name, str)
                or not name.strip() or any(c in name for c in "\r\n\x00")
                or not isinstance(position, (list, tuple)) or len(position) != 2
                or any(type(v) not in (int, float) or not math.isfinite(v) for v in position)
                or (coordinate_space == 'cst' and any(not 0 < v < 100000 for v in position))
                or (coordinate_space == 'native' and any(not -50000 < v < 50000 for v in position))):
            raise CircuitError('circuit_spec_invalid', 'Existing object and two coordinates in the selected coordinate space required')
        obj = self.adapter.select(kind, name)
        if not obj.DoesExist():
            raise CircuitError('circuit_topology_invalid', 'Schematic object does not exist', kind=kind, name=name)
        before = [obj.GetPositionX(), obj.GetPositionY()]
        self._spec = None
        try:
            if coordinate_space == 'native':
                from cst_automation.circuit_coordinates import native_position_to_cst
                setter_position = native_position_to_cst(position)
            else:
                setter_position = list(position)
            obj.Position(*(str(v) for v in setter_position))
            after = [obj.GetPositionX(), obj.GetPositionY()]
        except Exception as exc:
            raise CircuitError('circuit_build_partial', 'Position write or readback failed',
                               stage='set_position', kind=kind, name=name,
                               requested=list(position), before=before) from exc
        return {'kind': kind, 'name': name, 'requested': list(position), 'coordinate_space': coordinate_space,
                'setter_position': list(setter_position), 'before': before,
                'readback': after, 'native_position_readback': True, 'solver_verified': False}

    def set_properties(self, block_name, properties, *, units):
        block = next((b for b in self.inspect()["blocks"] if b["name"] == block_name), None)
        if block is None:
            raise CircuitError("circuit_topology_invalid", "Unknown block", block_name=block_name)
        parameters = (self._spec or {}).get("parameters", {})
        data = validate_circuit_spec({"schema_version": 1, "parameters": parameters,
                                      "blocks": [{"name": block_name, "type": next((t for t in BLOCK_TYPES if t.rsplit('\\', 1)[-1].lower() == block['type'].rsplit('\\', 1)[-1].lower()), block["type"]),
                                                  "properties": properties, "property_units": units}]})
        try:
            result = self.adapter.properties(block_name, properties, units, parameters=parameters) if isinstance(self.adapter, NativeAdapter) else self.adapter.properties(block_name, properties, units)
        finally:
            self._spec = None  # No verified cache remains after any attempted mutation.
        return {"block_name": block_name, "readback": result, "invalidated": "all_dependent_circuit_tasks", "resolved_si": data["resolved_si"]}

    def configure_task_execution(self, task_name, expected_type, *, parallelization=None, result_options=None):
        """Configure explicit existing task options; caller owns session and saving."""
        from .task_execution import configure_task_execution
        self._spec = None
        return configure_task_execution(self.adapter.schematic, task_name, expected_type,
                                        parallelization=parallelization, result_options=result_options)

    def configure_transient_task(self, task_name, settings, *, create=False):
        from cst_automation.circuit_tasks import transient_settings
        data = transient_settings(settings)  # Invalid data must not load/access the SDK.
        if not isinstance(task_name, str) or not task_name.strip() or any(c in task_name for c in '\r\n\x00') or type(create) is not bool:
            raise CircuitError('circuit_spec_invalid', 'Explicit task name and boolean create required')
        self._spec = None
        try:
            return self.adapter.configure_transient_task(task_name, data, create=create)
        except CircuitError:
            raise
        except Exception as exc:
            raise CircuitError('circuit_build_partial', f'Transient configuration interrupted: {exc}',
                               stage='configure_transient_task', task_name=task_name) from exc

    def configure_steady_state_task(self, task_name, settings, *, create=False):
        """Configure transient shooting only; source compatibility needs separate validation."""
        from cst_automation.circuit_tasks import steady_state_settings
        data = steady_state_settings(settings)
        if not isinstance(task_name, str) or not task_name.strip() or any(c in task_name for c in '\r\n\x00') or type(create) is not bool:
            raise CircuitError('circuit_spec_invalid', 'Explicit task name and boolean create required')
        self._spec = None
        try:
            return self.adapter.configure_steady_state_task(task_name, data, create=create)
        except CircuitError:
            raise
        except Exception as exc:
            raise CircuitError('circuit_build_partial', 'Steady-state configuration interrupted: ' + str(exc),
                               stage='configure_steady_state_task', task_name=task_name) from exc

    def configure_task_ports(self, task_name, ports):
        from cst_automation.circuit_ports import task_port_settings
        from cst_automation.circuit_configuration import configuration_name
        configuration_name(task_name)
        data = task_port_settings(ports)
        self._spec = None
        try:
            return self.adapter.configure_task_ports(task_name, data)
        except CircuitError:
            raise
        except Exception as exc:
            raise CircuitError('circuit_build_partial', f'Port configuration interrupted: {exc}',
                               stage='configure_task_ports', task_name=task_name, requested=data) from exc

    def configure_nonlinear_model(self, block_name, settings, *, create=False):
        from cst_automation.circuit_models import nonlinear_model_settings
        from cst_automation.circuit_configuration import configuration_name, require
        configuration_name(block_name)
        require(type(create) is bool, 'create must be boolean')
        data = nonlinear_model_settings(settings)
        self._spec = None
        try:
            return self.adapter.configure_nonlinear_model(block_name, data, create=create)
        except CircuitError:
            raise
        except Exception as exc:
            raise CircuitError('circuit_build_partial', f'Model configuration interrupted: {exc}',
                               stage='configure_nonlinear_model', block_name=block_name, requested=data) from exc

    def validate(self, *, task_name):
        task = self.adapter.task(task_name)
        dependencies = self.inspect_dependencies()
        missing = [f for f in dependencies["files"] if not f.get("exists", False)]
        return {"ok": not missing and dependencies.get("complete") is True and not dependencies.get("unknown"), "task": task, "dependencies": dependencies,
                "unknown": dependencies.get("unknown", []), "solver_verified": False}

    def link_em(self, *, block_name, source, port_map, parameter_map):
        if not isinstance(port_map, list) or not port_map:
            raise CircuitError("circuit_spec_invalid", "Explicit nonempty port_map required")
        for entry in port_map:
            if not isinstance(entry, dict) or not all(k in entry for k in ("pin_name", "port_id", "mode", "reference", "polarity")) or entry["polarity"] not in (-1, 1):
                raise CircuitError("circuit_spec_invalid", "Each port map requires pin/port/mode/reference/polarity")
        if not isinstance(parameter_map, dict):
            raise CircuitError("circuit_spec_invalid", "parameter_map must be a mapping")
        self._spec = None
        return self.adapter.link_em(block_name=block_name, source=source, port_map=port_map, parameter_map=parameter_map)

    def inspect_dependencies(self):
        return self.adapter.dependencies()

    def bundle(self, destination):
        from .links import bundle_project
        self.app.save()
        return bundle_project(self.app.cst_file.filename(), self.inspect_dependencies(), destination)

    def run_checked(self, task_name, *, mode, expected_results, reuse="never", note="", result_selectors=None):
        from .run import run_checked
        return run_checked(self, task_name, mode=mode, expected_results=expected_results, reuse=reuse, note=note,
                           result_selectors=result_selectors)

    def run_parameter_study(self, spec):
        """Run a fixed-topology point sequence with append-only case archives."""
        from .study import run_parameter_study
        return run_parameter_study(self, spec)
