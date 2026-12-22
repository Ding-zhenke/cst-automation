"""Sparse documented CST 2026 excitation and steady-state controls."""
import math


# Evaluate against CST's monitor list when the history entry runs, including
# after reopens/rebuilds. Names and Python-side creation order are unreliable.
_COUNT_FARFIELDS = """Dim tdIndex As Long, tdFarfields As Long, tdFarfieldIndex As Long
tdFarfields = 0
For tdIndex = 0 To Monitor.GetNumberOfMonitors - 1
    If Monitor.GetMonitorTypeFromIndex(tdIndex) = "Farfield" Then
        tdFarfields = tdFarfields + 1
        tdFarfieldIndex = tdIndex
    End If
Next tdIndex"""
_POWER_CHECK = 'Solver.AddStopCriterion "All Radiated Powers", "0.004", "1"'
_S_CHECK = 'Solver.AddStopCriterion "All S-Parameters", "0.004", "1", "True"'


def _stop_commands(s_check=_S_CHECK):
    return f"""Solver.RemoveAllStopCriteria
{s_check}
{_COUNT_FARFIELDS}
If tdFarfields > 0 Then
    {_POWER_CHECK}, "True"
End If"""


def time_solver_defaults():
    return f"""With Solver
    .Reset
    .Method "Hexahedral"
    .SteadyStateLimit "-30"
End With
{_stop_commands()}"""


def first_farfield_check():
    """Append after monitor creation. One group covers all frequencies."""
    return f"""If LCase(GetSolverType()) = "hf time domain" Then
    {_COUNT_FARFIELDS}
    If tdFarfields = 1 Then
        {_POWER_CHECK}, "True"
    End If
End If"""


def delete_monitor_commands(name):
    """Disable power checks only on removal of the final Farfield."""
    return f"""Dim tdLastFarfield As Boolean
tdLastFarfield = False
If LCase(GetSolverType()) = "hf time domain" Then
    {_COUNT_FARFIELDS}
    If tdFarfields = 1 Then
        tdLastFarfield = (Monitor.GetMonitorNameFromIndex(tdFarfieldIndex) = "{name}")
    End If
End If
Monitor.Delete "{name}"
If tdLastFarfield Then
    {_POWER_CHECK}, "False"
End If"""


def commands(settings):
    if not isinstance(settings,dict) or not settings or set(settings)-{'excitation_port','excitation_mode','pulse_widths','steady_state_db','normalization_ohm','s_parameter_stop'}:
        raise ValueError('Explicit supported time-domain controls required')
    lines=[]
    for key,native in [('excitation_port','StimulationPort'),('excitation_mode','StimulationMode'),('pulse_widths','NumberOfPulseWidths')]:
        if key in settings:
            value=settings[key]
            if type(value) is not int or not 1<=value<=100000:raise ValueError(key+' must be a positive bounded integer')
            lines.append(f' .{native} "{value}"')
    if 'steady_state_db' in settings:
        value=settings['steady_state_db']
        if type(value) not in (int,float) or not math.isfinite(value) or not -80<=value<=0:raise ValueError('Invalid steady-state level')
        lines.append(f' .SteadyStateLimit "{value}"')
    if 'normalization_ohm' in settings:
        value=settings['normalization_ohm']
        if type(value) not in (int,float) or not math.isfinite(value) or value<=0:raise ValueError('Positive reference impedance required')
        lines.extend([' .AutoNormImpedance "True"',f' .NormingImpedance "{value}"'])
    code = ['With Solver', *lines, 'End With'] if lines else []
    if 's_parameter_stop' in settings:
        stop=settings['s_parameter_stop']
        if not isinstance(stop,dict) or set(stop)!={'threshold','checks','frequency_range'}:raise ValueError('Explicit S-parameter stop settings required')
        threshold=stop['threshold'];checks=stop['checks'];band=stop['frequency_range']
        if type(threshold) not in (float,int) or not 0<threshold<1 or type(checks) is not int or not 1<=checks<=100:raise ValueError('Invalid S stop threshold/check count')
        if not isinstance(band,(list,tuple)) or len(band)!=2 or any(type(v) not in (int,float) or not math.isfinite(v) for v in band) or not 0<band[0]<band[1]:raise ValueError('Increasing finite frequency range required')
        text=','.join(format(v,'.15g') for v in band)
        code.append(_stop_commands(
            f'Solver.AddStopCriterionWithTargetFrequency "All S-Parameters", "{threshold}", "{checks}", "True", "{text}"'))
    return '\n'.join(code)

def fd_excitation(port,mode):
    if type(port) is not int or type(mode) is not int or not 1<=port<=10000 or not 1<=mode<=10000:raise ValueError('Positive explicit port and mode required')
    return f'With FDSolver\n .Stimulation "{port}", "{mode}"\nEnd With'
