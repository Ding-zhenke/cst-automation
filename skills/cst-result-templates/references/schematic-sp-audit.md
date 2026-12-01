# 可移植的 DS 静态 SP 审计模板

标准 S 矩阵文件优先使用 [内置 Touchstone Export](touchstone-export.md#design-studio)。
原厂模板已调用 `DS.TouchstoneExport`，有逐次文件命名；它的源码也注明
Parameter Sweep task 的参数文本可能为空。需要可靠的结构参数关联时，使用
保存后 `CircuitResult.export_touchstone_sweep` 逐正 Schematic Run ID 导出并读取存储参数。
不要从文件序号、当前参数或最大 ID 推断工况。

这里的可选 Python 模板补充**回调时矩阵审计**，不会替代 Touchstone 导出、
结构参数关联或三维求解。它将原生复数矩阵、频率轴、精确树路径、端口顺序、
框架 Result ID 和内容摘要存入一个 JSON；返回的 0D 值只是审计的复数样本数。
原生电路与 EM 是否更新仍须由任务日志、源参数和存储结果另行核验。

## 文件与环境

规范源码是运行库 `cst_automation/templates/schematic_sp_audit.py`；插件携带
`skills/cst-result-templates/scripts/schematic_sp_audit.py` 的同字节副本。
生成后的 `.py/.rtpy` 自包含，仅用 Python 标准库和 CST 自带 `cst.tbpp`，
不要求 CST 内置解释器安装本项目、NumPy 或 MCP。源码没有本机安装路径、私有
模型或扫描值。`output_directory` 等配置由使用者在准备时明确提供。

## 生成与暂存

在本轮新建工作目录运行准备代码，所有示例变量均应由已核对的工程提供。
`matrix_tree_paths[i][j]` 对应输出端口 i、输入端口 j，必须是完整方阵，
不能按未经核验的引脚序号生成物理端口映射。

```python
from pathlib import Path
from cst_automation.templates import write_schematic_sp_audit_template
from cst_automation.result_templates import stage_python_result_template

# work_dir、actual_sp_task、verified_ports、verified_matrix_paths 和 native_unit
# 来自当前工程；output_directory 为当前任务内明确的绝对路径。
settings = {
    "output_directory": str((work_dir / "sp_audit").resolve()),
    "task_name": actual_sp_task,                 # 不带 Tasks\ 前缀
    "port_order": verified_ports,                # 真实端口/模式标签
    "matrix_tree_paths": verified_matrix_paths,  # 含 Tasks\ 前缀的原生完整叶路径
    "frequency_unit": native_unit,               # Hz/kHz/MHz/GHz/THz
}
prepared = write_schematic_sp_audit_template(
    work_dir / "schematic_sp_audit.py", settings=settings,
)
staged = stage_python_result_template(
    prepared["path"], work_dir / "template_library",
    group="Audits", name="Schematic SP audit",
)
```

两个函数只写文件，不连接 CST，不调用 `define/evaluate`，不注册模板。
目标文件已存在时拒绝覆盖。若只持有插件脚本，也可复制为 `.rtpy`，在源码的
`DEFAULT_SETTINGS_JSON` 中填写同样五个字段的 JSON 字符串；首次 `define`
将它们写入 CST 持久化 settings。已有非空 settings 不会被源码默认值覆盖。

## 原生绑定与执行边界

在所属工程的 DS 官方 Post-Processing 对话框，从已加入 CST library paths 的
暂存库选择模板；核对 SP 在 Post 之前，所需参数化历史选 `On (Parametric)`，
保存并重开检查绑定与设置。此步骤需要真实 CST 环境；暂存回执不代表已经完成。
源码更新可使用现有 `replace_embedded_python_result_template`，但只适用于已有
绑定，仍需原生保存、重开核验。项目复制到其他电脑时要检查持久化输出目录。

现有 `register_python_result_template(parent_task, hb_task, ...)` 的版本受限
注册器检查 `hb_task` 为 `spectral lines`，**不能用于静态 SP 链**。它不是此模板
首次绑定的快捷入口，也不应为了使用它把 SP 改成 HB。没有原生首次绑定证据时，
交付状态应写成“源码和暂存完成，SP 原生绑定未验证”。

模板声明 `0D / single_run`，接受框架官方 `eval_params.result_id`。
只允许形如 `Schematic:RunID:3` 的正 ID，并要求每个矩阵叶均存在该 ID；
ID 0、空值、其他域、缺项、频率轴或单位不一致都会报错。框架可能不给出可用
的 SP 正 ID，或 Post 与 SP 的身份并不一致；此时不做 last/max 回退，应改用
保存后的 CircuitResult 导出与参数核对。`single_run` 表示本模板不声明交互式
All Runs 评估能力，不妨碍原生任务按其配置在每轮运行后调用 Post。

输出以完整内容 SHA-256 命名；重复相同审计幂等，同 ID 的不同数据保留为新文件。
JSON 内 `parameter_combination=null` 和 `parameter_association_status` 明确
表示还未解析存储参数；`freshness_verified/em_update_verified=false` 表示
回调 ID 本身不是本轮 SP/EM 重新计算的证据。字段 `source_impedance_verified=false`
也明确该模板没有核验或重归一化阻抗。模板不导出场图。

## 官方依据与验证范围

对本机 CST 2026 安装只做了文本读取：

- `Online Help/mergedProjects/DES/analysis/postprocessing/post_processing_template_layout_python.htm`：
  官方 define/evaluate 参数名、持久化 settings、`eval_params.result_id`、返回 Result0D。
- `AMD64/python_cst_libraries/cst/tbpp/data_types.py`：EvaluateParameters 只有 name/result_id。
- `Online Help/mergedProjects/VBA_DES/special_vbacommands/result_tree_object.htm` 与
  `result1dcomplex_object.htm`：按原始字符串 ID 取结果，读取 x/yre/yim 与单位。
- 同目录 `projectobject.htm`：GetParameterCombination 的参数输出采用 VBA ByRef；
  本模板没有猜测其 Python 返回类型，也没有读取当前参数冒充历史组合。
- `Library/Result Templates/S-Parameters/- Touchstone Export^+MWS+DS.rtp`：
  DS 内置导出、逐次文件命名及参数清单的限制。

专门离线测试用 fake CST 对象检查精确 ID、完整方阵、复数数据、单位、错配拒绝、
重复运行和配置/暂存边界。没有打开 CST、绑定模板或执行求解；新模板的原生回调
和扫描行为仍需在用户授权的新建工程目录内验收。
