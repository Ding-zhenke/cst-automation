# CST 2026 兼容接口与更新合并

本页记录更新库时保留的接口契约。配套离线测试捕获命令和调用目标，不能代替目标安装版本的原生读回或求解验收。

| 场景 | API 与行为 |
|---|---|
| 周期单元的 Floquet 端口 | `app.create_floquet_port("Zmax", number_of_modes=2, reference_plane_distance=0)` 配置指定 Z 面；先设置 unit-cell 和相应 Z 面边界。仅接受 `Zmin`/`Zmax`（大小写不敏感），模式数为正整数；不重置另一面或模式排序。非空 `label`/`folder`、数字端口 ID 在写入前报错。 |
| 含 z 坐标或表达式的直线 | `app.create_line(x1, y1, z1, x2, y2, z2, ...)` 用两个 `Polygon3D.Point` 保留端点，不依赖二维 `Line.Point1/Point2`。 |
| 恢复坐标系 | `app.reset_wcs()` / `app.wcs_reset()` 显式恢复法向、U 方向、原点并激活 global，不使用 `WCS.Reset`。仅切换到全局坐标、不重定义局部坐标时，使用 `activate_global_wcs()`。 |
| 选择既有扫描序列 | `app.configure_parameter_sweep(sequence="Sequence1", start=False)` 启用指定序列并保留其他序列；空字符串保留选择。该兼容接口的 `start` 默认仍为 `True`，仅配置时必须显式传 `False`。 |
| 启动扫描 | `app.start_parameter_sweep()` 调用 `model3d.ParameterSweep.Start()`；启动不写入 History 事务。必须已获求解授权且确认原任务不在途，不用重放调用判断结果。 |
| 创建扫描轴 | `configure_sweep`、`add_parameter_sweep_sequence`、`add_sweep_parameter_samples` 保留新版有限数值、命名与样本数检查；不通过 Reset 清空已有扫描。 |
| 单位 | `set_units()` 将长度/频率/时间/温度写入 model3d，将电压/电流/电阻/电感/电容交给关联 schematic。Celsius/Kelvin/Fahrenheit 别名大小写不敏感；CST 单位符号原样传递。`get_units()` 支持同名量的大小写查询，电气量也从 schematic 查询；未知维度或读回失败返回 `unknown`。 |

非对称边界方向和非 ASCII 路径错误诊断采用上游已有修复。合并时不要把旧的“全部单位写入 model3d”实现覆盖到新版，也不要用旧的扫参字符串拼接替代新版轴校验。

使用入口见[建模 API](../packages/cst_solver.md)、[参数研究](../../skills/cst-parameter-study/SKILL.md)和[诊断](../../skills/cst-diagnostics/SKILL.md)。
