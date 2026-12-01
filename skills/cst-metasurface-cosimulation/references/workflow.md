# 端口化、结构扫描与加载S参数

## 端口接口

保留辐射金属、真实二极管焊盘、接触金属、过孔、介质叠层以及必要偏置/接地结构。将选定器件的3D集总支路替换为内部离散端口，并在DS中接回对应器件；寄生R/L/C、封装与焊盘只能在约定位置计算一次。端口化改变网络表示，要保留旧结果作对照，不能继承旧加载模型的求解有效性。

有接触宽度的焊盘跨接采用两条有序接触边定义面端口。`pick_clear`→拾取两边→`create_discrete_face_port`；其 `p1/p2` 是 picked=True 的参考坐标，不是自由空间端点，也不能代替实际边长。点端口适用于经过说明的局部点接触。不能用 `create_lumped_face_element` 代替端口后又在DS重复加载。见 [端口创建和接触边](../../cst-modeling/references/model-operations.md#微带接触边)。

端口几何保留参数表达式；扫间隙、盘尺寸、厚度、角度时，接触边/端点要随结构运动。转换必须核对当前导体、顺序、跨接面、长度、阻抗、其他端口和保存重开结果。端点坐标正确不证明有限面接触或电气连接正确。

为当前工程建立映射表，至少包含：

| 层次 | 必须保留的身份 |
|---|---|
| 外部EM通道 | Floquet面、模式编号、TE/TM或已核实极化基、入射角/周期相位、传播或倏逝属性、参考面、归一化 |
| 内部器件结口 | 离散端口号、A/K或有向P1/P2、真实接触对象/边、参考阻抗 |
| DS连接 | self-EM块名、实际 `pin_name` 和参考引脚、器件两端、外部测量端口号 |
| 输出矩阵 | response/excitation顺序、保留的外部模式、是否重归一化、最终参考阻抗 |

矩阵阶数来自实际保留的端口模式，不是器件数或图上引脚数。两个周期面各有两种传播极化时通常需要四个外部通道；不要把这个例子固定成任何超表面的四端口规则。模式截断、角度、参考面和极化改变都属于EM输入变化。Floquet自然波阻抗、离散端口参考阻抗、DS端接阻抗和文件归一化阻抗不是同一个量；不要统一猜为50 Ω。

## 同工程原理图

1. 使用同一参数化 `.cst` 中的实际self-MWS块。`link_em(..., source="self", port_map=..., parameter_map=...)`只选择已有块并核对可连接的引脚名，当前返回的requested映射是意图记录，不能据此声称原生模式、参考端、极性或参数绑定已写入。
2. 从 `list_pins` 读取连接名；不要用显示标签或 `pin_index` 代替。浮置结口需要两端参考时，先对未接线的同工程EM块调用 `app.circuit.expose_em_port_references(block_name, expected_pins=[实际有序pin_name], allow_layout_reset=True)`，再用返回的新引脚接线。原生 `SetDifferentialPorts(True)` 会重置自定义引脚名称/布局；API检查旧引脚、目标无连接，并读回参考口设置、非参考物理口数和完整引脚表。已启用时只读返回；不自动拆线或重试部分写入。所属会话用 `circuit/build` 的同名operation，要求 `circuit-em-port-references-v1`。额外参考引脚不增加EM物理端口矩阵阶数，也不自动认证Floquet模式/极性映射，不能照搬微带接地支路。
3. 在内部结口接回串/并联RLC、已确认的二极管模型或SPICE子电路。外部端口仅测量需要保留的辐射/馈电模式；所有被消去的内部器件口由实际电路闭合。检查没有重复的3D器件、悬空参考、短接的A/K或漏接偏置返回。
4. 对固定RLC两态使用SP任务；真实二极管小信号SP先确认偏置和工作点。设置明确频带/采样，并保证EM覆盖该频带；保存原理图任务和端口阻抗读回。SP任务当前只提供结果的线性网络矩阵，不能代替非线性大信号器件验证。

## 参数依赖

| 改变内容 | 所需更新 |
|---|---|
| 金属/介质几何、材料、边界、周期/入射角、端口几何或模式 | 参数读回→几何更新→完整EM→self块更新→DS SP→归档 |
| 仅DS里的固定RLC/模型属性，EM输入完全不变 | 可物理上复用相同EM，再运行各器件态SP；实际执行路径必须证明源EM身份 |
| 偏置同时改变3D半导体材料 | 按EM变化处理，不能当作纯电路态 |

直接向元件写入的数值属性已被固化时，改变同名全局参数不会自动更新它。使用显式 `block/property/unit` 绑定逐点写入并读回，或核对原生表达式绑定真实存在。全局EM参数值采用工程原生单位；`unit`声明不会替调用方完成单位猜测或自动换算。

## 扫描执行

优先使用能够表达并已核实依赖关系的CST原生参数任务链：每个几何点更新EM，再计算DS SP，最后执行Post。不能把配置了Parameter Sweep、点了普通单次EM运行或仅执行Post说成整个场路扫描已执行。结构扫描必须验收两个不同几何点的实际输入与不同工况输出。

现有显式逐点后端是 `app.circuit.run_parameter_study(spec)`。它会修改、求解和保存；SDK-free预检为 `normalize_parameter_study(spec)`。仅支持固定拓扑、纯电路或唯一同工程self-EM块；不自动展开笛卡尔积，不接管外部/多个EM块，不接受原生扫描父任务或双向瞬态联合。

每点顺序：写入并读回全部值→需要时rebuild/save→EM `run_checked`→指定原生结果文件更新、原生SUCCESS和参数匹配→DS叶任务 `run_checked(reuse="never")`→读取复数结果→固定源快照→保存汇总。`scope="em"` 必须附 `em.results`；全部执行源用当前 `run_id=0`，每点即时固定数据，后续历史读归档。

当前后端只要存在 `em` 就每点重算EM；同工程带self-EM又省略 `em` 会被拒绝。因此不能声称它已实现“每个几何只算一次EM，然后自动复用两个器件态”的缓存优化。若要避免重复EM，应使用已验证的原生依赖任务链或后续显式复用实现，不能通过删依赖或伪造fresh标记绕过。

通过所属会话Python/CLI提交同一规格：

```python
job = manager.submit(session_id, credential, request_id, "circuit", {
    "project_id": project_id,
    "kind": "study",
    "settings": {"operation": "run_parameter_study", "spec": study_spec},
})
```

新worker需声明 `circuit-parameter-study-v1`。准入要求未绑定其他受保护工作流、无遗留ownership marker、已保存注册工程和空闲已解析会话；提交与执行都核对规格摘要和工程保存摘要。绑定EM-only或参数→EM→HB契约的工程仍禁止用此入口绕开契约。旧worker拒绝时先等安全升级，不开第二连接。可选MCP的所属会话提交走相同门槛；独立 `run_circuit_parameter_study` 工具不等于所属会话路由。

## 逐工况数据

需要每个几何×器件态完整外部N×N的复数矩阵，所有元素须有共同频轴、任务、工况和单位；不能只保存S11/S21或把多个run求交后静默丢点。`matrix[i][j]` 为响应i、激励j。内部结口已加载后通常不出现在最终外部矩阵；裸EM多端口矩阵另存以支持再次加载。

当前已保存原生DS历史使用 `CircuitResult.export_touchstone` / `export_touchstone_sweep`：显式提供实际 `matrix_paths`、`port_order`、`reference_ohm`、频率单位和正Run ID；扫参要求各叶完整覆盖同一run集合，并用 `expected_parameters` 核对计划中的结构与器件态。`run_id=0`不是稳定历史标识，不能拿当前别名冒充全部历史。逐点study使用 `StudyResult.export_touchstone_sweep` 从不可变case归档导出，不反向读取当前run0。

以下代码用于已有批次的离线导出。`matrix_results` 中每个名字必须是提交study时指定的 `task.results[].name`；按真实外部通道数构造完整方阵。`verified_*` 是已核对的工程输入，不是默认值：

```python
from cst_solver.circuit import StudyResult

export = StudyResult(batch_path).export_touchstone_sweep(
    new_output_dir,
    matrix_results=verified_result_name_matrix,
    port_order=verified_external_mode_order,
    reference_ohm=verified_common_real_reference,
    frequency_unit=verified_native_frequency_unit,
)
```

默认要求计划中所有点成功，输出每case的 `.sNp` 和 `manifest.json`；未完成批次仅能显式选 `case_ids` 导出已成功子集，并说明缺点。导出前检查case摘要、完整矩阵、共同频轴、同一任务与源Run。输出目录必须是新目录，写入中断不发布部分最终目录。归档是执行证据的载体，导出不额外认证收敛或重算EM。

现有Touchstone v1写出仅支持共同正实标量参考阻抗，不进行重归一化。不同端口、复数或频变参考不能仅修改文件头；先完成有来源的波转换/重归一化，或保留原生复数数组与逐口参考元数据并报告限制。不能为满足文件格式自行改物理端口阻抗。

每个case保留几何参数、器件态/属性SI读回、EM源身份与摘要、DS任务/run身份、端口映射、频轴、完整复S、文件哈希及状态。归档中parameter要覆盖实际工况，原生sidecar可能只含变动参数，不能作为完整身份的唯一依据。用Touchstone读回逐项比较源复S；保存第一点后执行第二点，确认第一点未覆盖。

需要CST内部自动输出时，按 [结果模板](../../cst-result-templates/SKILL.md)使用原生Touchstone模板，并实际绑定SP→Post顺序。需要单独保留框架Result ID与完整复矩阵审计时，可用[仓库Python模板](../../cst-result-templates/references/schematic-sp-audit.md)。该Python模板不替代Touchstone导出或参数关联；首次静态SP绑定仍需已验证的原生UI路径，现有HB注册API不能拿来注册SP。模板源码存在、暂存成功、绑定持久化、模板执行、文件与源矩阵一致是不同证据。模板不启动EM或SP；它只处理上游已完成的当前工况，输出名称必须区分几何与器件态。
