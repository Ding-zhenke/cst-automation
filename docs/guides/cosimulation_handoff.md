# CST 与 ADS 场路交接

已有可用 EM 数据时，先核对目标电路真正需要的网络，再决定是否补算。
`cst_automation.cosimulation.review_handoff` 是离线检查函数。输入来自两边各自的记录，
范围覆盖共用实数参考阻抗的线性网络。它读取指定文件并返回字典，差异以 `ValueError` 标出。

## 选择路线

| 任务 | 来源 | 目标 | 检查 |
|---|---|---|---|
| CST 同工程 Design Studio 本征 EM 块 | CST EM 任务回执、实际频率轴与物理端口表 | 同工程 EM 块接线和电路任务要求 | `cst`，可直接使用原工程 |
| CST EM 扫描 → ADS | `Result.export_touchstone_sweep` 的 `manifest.json` 和已确认的数据摘要 | 网表中实际使用的 SNP、引脚顺序与分析要求 | `ads`，按正 Run ID 逐工况核对 |
| CST 文件块、内嵌网络、MOR 拟合 | 已提取线性数据、拟合记录 | 对应文件或内嵌块 | 用[专用检查](saved_em_qualification.md)核对映射、低频与拟合误差 |

## 使用示例

以下示例中，EM 数据覆盖 1 至 8 GHz，线性电路分析要求 4 至 5 GHz。
`source` 来自 EM 侧，`target` 来自接收侧，端口按各自实际引脚顺序列出。
由物理端口表将两边名称换成同一组唯一标识。把设计中的参考面移动、地端约定、器件极性记录在接线表。

```python
from cst_automation.cosimulation import review_handoff

source = dict(project_id="board_v2", run_id=7, port_order=["RF1", "RF2", "load"],
              reference_ohm=50, fmin_hz=1e9, fmax_hz=8e9)
target = dict(project_id="board_v2", run_id=7, port_order=["RF1", "RF2", "load"],
              reference_ohm=50, fmin_hz=4e9, fmax_hz=5e9)
native = review_handoff("cst", source, target)
```

原生当前 Run 0 还须在两边给出同一 `em_job_id` 与 `saved_digest`（该 EM 基线的 SHA-256）。
受管任务继续执行[所属会话工作流](workflow_enforcement.md)。同工程设计直接检查本征块，免去中间导出。

ADS 路线在前述字段上补充选定 EM 工况的已审阅摘要和实际网表文件。
`project_id` 与 `run_id` 均指向所用 CST 来源，ADS 数据集另行登记。

```python
ads = review_handoff(
    "ads", dict(source, sha256=reviewed_network_sha256),
    dict(target, network_path=(simulator_workdir / netlist_snp).resolve()),
    manifest_path=em_export_dir / "manifest.json",
)
```

`ads` 按原始导出格式校验实际文件的 Run ID、参数、S/RI、单位、阻抗、矩阵完整性、
频率单调性、样本数、频带与字节摘要。复制到 ADS 工作目录后可改文件名，保留内容与端口数。
原始导出清单没有工程标识及物理端口名称，这两项依靠调用方的来源记录和接线表交叉核对。
人工追加 DC、重归一化或重新排序后应单独记录派生数据和转换过程，并走对应的验证流程。

## 根据检查结果继续

- 输出 `fmin_hz`、`fmax_hz` 是来源覆盖端点，`network_sha256` 在原生路线为 `None`。
  `export_reference_observed` 记录导出清单中是否有原生参考阻抗读数，当前导出器只从 S11 项提取。
  对每个端口的实际阻抗、参考面和归一化再查原生读回。若是复数或分端口不一致的阻抗，需专项核对。
- 仅调整泵浦、偏置或负载时，复核新频率需求和接线后复用匹配的 EM 数据。HB 所需范围包括 DC
  和实际保留的混频产物，另查低频样本、拟合、插值与带外处理。端点覆盖只检查所给范围。
- 摘要、端口或运行号有差异时先核对原工程、导出目录、网表路径及目标映射。几何、材料、端口
  或参考面改变后，重新选择与当前设计一致的 EM 记录。检查结果保持 `solver_verified=False`，
  实际求解按原授权和任务日志、结果身份、收敛信息分别验收。
