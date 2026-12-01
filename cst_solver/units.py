# -*- coding: utf-8 -*-
"""
CST 单位设置 Mixin 模块
=======================
封装 CST Units 对象的单位设置功能（频率、长度、时间等）

@author: PC
"""


class UnitsMixin:
    """
    CST 单位设置 Mixin
    提供全局单位（频率、长度、时间、温度等）的设置
    """

    def set_units(self, frequency='GHz', length='mm',
                  temperature='Celsius', time='ns',
                  voltage='V', current='A', resistance='Ohm',
                  inductance='nH', capacitance='pF'):
        """
        设置 CST 工程中的全局单位

        :param frequency: str, 频率单位，如 'GHz', 'MHz', 'Hz'
        :param length: str, 长度单位，如 'mm', 'cm', 'm', 'um', 'nm'
        :param temperature: str, 温度单位，如 'Celsius', 'Kelvin'
        :param time: str, 时间单位，如 'ns', 'ps', 's'
        :param voltage: str, 电压单位，如 'V', 'mV'
        :param current: str, 电流单位，如 'A', 'mA'
        :param resistance: str, 电阻单位，如 'Ohm'
        :param inductance: str, 电感单位，如 'nH', 'uH', 'H'
        :param capacitance: str, 电容单位，如 'pF', 'uF', 'F'
        """
        temperature = {'celsius': 'degC', 'kelvin': 'K', 'fahrenheit': 'degF'}.get(
            str(temperature).lower(), temperature)
        f1 = f"""With Units
     .SetUnit "Frequency", "{frequency}"
     .SetUnit "Length", "{length}"
     .SetUnit "Temperature", "{temperature}"
     .SetUnit "Time", "{time}"
End With"""
        self.cst_file.model3d.add_to_history("Set Units", f1)
        schematic = getattr(self.cst_file, 'schematic', None)
        if schematic is not None:
            for dimension, value in (('Voltage', voltage), ('Current', current),
                                     ('Resistance', resistance), ('Inductance', inductance),
                                     ('Capacitance', capacitance)):
                schematic.Units.SetUnit(dimension, value)
        elif (voltage, current, resistance, inductance, capacitance) != ('V', 'A', 'Ohm', 'nH', 'pF'):
            raise RuntimeError('Electrical units require an associated schematic')

    # ================================================================
    # 查询单位（通过 CST 原生接口）
    # ================================================================

    def get_units(self, unit_type='length'):
        """
        查询当前工程中指定类型的单位

        :param unit_type: str, 单位类型
            length/frequency/time/temperature，或关联 schematic 的电气量；大小写不敏感
        :return: str, 单位字符串；未知维度或读回失败返回 'unknown'
        """
        try:
            dimension = str(unit_type).lower()
            if dimension in ('length', 'frequency', 'time', 'temperature'):
                units = self.cst_file.model3d.Units
            elif dimension in ('voltage', 'current', 'resistance', 'inductance', 'capacitance'):
                units = self.cst_file.schematic.Units
            else:
                return 'unknown'
            return units.GetUnit(dimension.capitalize())
        except Exception:
            return 'unknown'
