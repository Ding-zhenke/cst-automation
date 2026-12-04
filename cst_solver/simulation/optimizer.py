"""CST 2026 VBA_3D Optimizer Object, with separate configuration and start."""

import math
import re

from cst_solver.expressions import validate_parameter_name
from cst_solver.native import _quote


TRF = '"Trust_Region"'
S_LEAF = re.compile(r'S[1-9][0-9]*,[1-9][0-9]*(?::[1-9][0-9]*)?')


def _number(value):
    if type(value) not in (float, int):
        raise ValueError('Optimizer expects finite numeric values')
    try:
        value = float(value)
    except OverflowError as exc:
        raise ValueError('Optimizer number out of range') from exc
    if not math.isfinite(value):
        raise ValueError('Optimizer expects finite numeric values')
    return value


def _parameters(parameters):
    if not isinstance(parameters, dict) or not parameters:
        raise ValueError('Supply a nonempty named parameter mapping')
    values = {}
    for name, row in parameters.items():
        if (validate_parameter_name(name) != name or name.lower() in values
                or not isinstance(row, dict) or set(row) != {'min', 'max', 'initial'}):
            raise ValueError('Each unique parameter requires min, max and initial')
        lo, hi, init = (_number(row[key]) for key in ('min', 'max', 'initial'))
        if lo >= hi or not lo <= init <= hi:
            raise ValueError(f'{name}: require min < max and min <= initial <= max')
        values[name.lower()] = (name, lo, hi, init)
    return list(values.values())


def _goals(goals):
    if not isinstance(goals, (list, tuple)) or not goals:
        raise ValueError('Supply at least one S-parameter goal')
    for goal in goals:
        if (not isinstance(goal, dict)
                or set(goal) != {'s_parameter', 'operator', 'target_db', 'band', 'weight'}):
            raise ValueError('Goals require s_parameter, operator, target_db, band and weight')
        leaf, operator, band = (goal[k] for k in ('s_parameter', 'operator', 'band'))
        if (not isinstance(leaf, str) or not S_LEAF.fullmatch(leaf) or operator not in ('<', '>')
                or not isinstance(band, (list, tuple)) or len(band) != 2):
            raise ValueError('Supply a native S leaf, < or >, and a two-frequency band')
        lo, hi = map(_number, band)
        target, weight = _number(goal['target_db']), _number(goal['weight'])
        if not 0 <= lo < hi or weight <= 0:
            raise ValueError('Require an ascending nonnegative band and positive weight')
        yield leaf, operator, target, lo, hi, weight


def _parameter_checks(rows):
    """Check native order by name. Its order can follow the project table."""
    lines = [
        f' If .GetNumberOfVaryingParameters <> {len(rows)} Then '
        'Err.Raise 513, "Optimizer", "Varying parameter count differs"',
        ' For i = 0 To .GetNumberOfVaryingParameters - 1',
        '  Select Case .GetNameOfVaryingParameter(i)',
    ]
    for name, lo, hi, init in rows:
        lines.append(f'   Case {_quote(name)}')
        for method, value in (('Min', lo), ('Max', hi), ('Init', init)):
            lines.append(f'    If Abs(.GetParameter{method}OfVaryingParameter(i) - ({value!r})) '
                         f'> {max(abs(value) * 1e-12, 1e-15)!r} Then '
                         f'Err.Raise 513, "Optimizer", "{name} {method} differs"')
    return lines + ['   Case Else', '    Err.Raise 513, "Optimizer", "Unexpected varying parameter"',
                    '  End Select', ' Next i']


def optimizer_code(*, parameters, goals, max_evaluations, domain_accuracy=0.01):
    """Prepare a config-only macro in project units with weighted MaxDiff goals."""
    rows = _parameters(parameters)
    goals = list(_goals(goals))
    if type(max_evaluations) is not int or not 2 <= max_evaluations <= 2147483647:
        raise ValueError('TRF max_evaluations must be an integer greater than one')
    accuracy = _number(domain_accuracy)
    if not 0 < accuracy <= 1:
        raise ValueError('TRF domain_accuracy must be in (0, 1]')
    lines = ['Sub Main', 'Dim goalID As Long', 'Dim i As Long']
    for name, *_ in rows:
        lines.append(f'If Not DoesParameterExist({_quote(name)}) Then '
                     f'Err.Raise 513, "Optimizer", "Missing parameter {name}"')
    lines += ['With Optimizer', f' .SetOptimizerType {TRF}', ' .StartActiveSolver True',
              f' .SetUseMaxEval True, {TRF}', f' .SetMaxEval {max_evaluations}, {TRF}',
              f' .SetDomainAccuracy {accuracy!r}, {TRF}', ' .SetDataStorageStrategy "All"',
              ' .SetAlwaysStartFromCurrent False', ' .SetUseDataOfPreviousCalculations False',
              ' .InitParameterList', ' .ResetParameterList']
    for name, lo, hi, init in rows:
        lines += [f' .SelectParameter {_quote(name)}, True',
                  f' .SetParameterMin {lo!r}', f' .SetParameterMax {hi!r}',
                  f' .SetParameterInit {init!r}']
    lines += _parameter_checks(rows)
    lines += [' .DeleteAllGoals', ' .SetGoalSummaryType "Sum_All_Goals"']
    for leaf, operator, target, lo, hi, weight in goals:
        path = _quote('1D Results\\S-Parameters\\' + leaf)
        lines += [' goalID = .AddGoal("1DC Primary Result")', ' .SelectGoal goalID, True',
                  f' .SetGoal1DCResultName {path}', ' .SetGoalScalarType "magdb20"',
                  f' .SetGoalOperator {_quote(operator)}', f' .SetGoalTarget {target!r}',
                  ' .SetGoalNormNew "MaxDiff"', f' .SetGoalWeight {weight!r}',
                  ' .SetGoalRangeType "range"', f' .SetGoalRange {lo!r}, {hi!r}', ' .UseSlope False']
    return '\n'.join(lines + ['End With', 'End Sub'])


def start_code(parameters=None):
    """Verify the selected bounds again immediately before the native Start."""
    lines = ['Sub Main', 'Dim i As Long', 'With Optimizer']
    if parameters is not None:
        lines += _parameter_checks(_parameters(parameters))
    return '\n'.join(lines + [' .Start', 'End With', 'End Sub'])
