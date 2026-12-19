# 从设计要求到 CST 工程

## 三个入口

| 入口 | 用途 | 例子 |
|---|---|---|
| Python API | 定义模型、保留公式、执行单项操作或组合流程 | `app.create_brick(0, "L", 0, "W", 0, "h", "board")` |
| Schema 与调用签名 | 描述方法名、参数、类型和范围，校验 JSON 数据 | 一条调用用 `method`、`args`、`kwargs` 表达 |
| CLI（命令行接口） | 查函数、做离线检查，或向原 worker 提交、查询任务 | `python -m cst_automation api create_brick` |

建模规则由[建模技能](../../skills/cst-modeling/SKILL.md)和下述计划承载。直接调用 Python 或手动发 `model_api` 时，尺寸和频率可以是具体数值。Codex 新建 MWS 默认走计划。命令行与 Python 共享检查函数和会话记录。Windows 非交互命令使用[后台启动器](../../skills/README.md#执行环境)。以下按模块参数展示。

```text
python -m cst_automation api 参数化建模
python -m cst_automation prepare-build --stages stages.json --preview cube.svg
python -m tpc_service.sessions --root ROOT --reference REF status
python -m tpc_service.sessions --root ROOT --reference REF wait-build --job-id JOB
python -m cst_automation review-handoff --input handoff.json
python -m cst_solver doctor --json
```

`ROOT` 与 `REF` 换成会话根及本对话私有引用文件的绝对路径。完整计划用[后台建模 CLI](task_cli.md)。调度器负责接续后续阶段，所属 worker 执行单个请求。旧版同步 `run_build` 仍由调用方进程推进。

## 为何要单独检查计划

原有 `preview_digest` 校验单批调用内容，`depends_on` 检查指定前序操作成功。调用方可以省略依赖，调用摘要也没有包含预览图或几何期望。一次历史抽样中，245 批成功的 CST 建模调用均有调用摘要，15 批写明前序依赖。34 次频带设置中 12 次使用固定值。103 批包含形状操作的调用中，18 批在下一次写入前有原生检查记录。人工核对和其他渠道的读回可能未被记录。这些数字说明靠调用回执很难还原设计审查过程。

## Codex 新建 MWS

1. 记录工程目标、单位、坐标、材料与端口表。从同一份参数源生成等比例预览、阶段输入和验收值。预览标尺寸及参考面，提交前等待设计审阅。已审阅设计内的实现纠错沿用原授权。
2. 用 `prepare_build` 离线校验。首阶段设置单位并用 `para` 按依赖声明参数，说明写在 `expression`，公式写在 `value`。随后按需定义材料，构造几何，创建端口，配置边界和求解设置。几何必需，纯几何可在此结束。涉及电磁设置时声明并使用 `fmin`、`fmax`。时域求解器重置放在频带前。
3. 把实际审阅的摘要与预览一同记录。摘要包含预览和导入文件的内容、阶段调用与预期读回，用户的审阅由执行者记录。计划输入为 UTF-8 JSON 数组，可用下例生成。示例预览文件由设计源提供。

```python
import json
from pathlib import Path
from cst_automation.model_plan import prepare_build

side = 2
params = [("side", side, "立方体边长 (mm)"), ("fmin", 0, "频带下限 (GHz)"),
          ("fmax", 10, "频带上限 (GHz)")]
stages = [
    dict(kind="parameters", calls=[dict(method="set_units")] + [
        dict(method="para", args=[name, value], kwargs=dict(expression=note))
        for name, value, note in params]),
    dict(kind="geometry", calls=[
        dict(method="create_brick", args=[0, "side"] * 3 + ["cube"])],
        expect=dict(solids={"component1:cube": dict(material="PEC", volume=side**3)})),
    dict(kind="settings", calls=[dict(method="set_frequency_range", args=["fmin", "fmax"])])
]
Path("stages.json").write_text(json.dumps(stages, ensure_ascii=False), encoding="utf-8")
plan = prepare_build(stages, preview="cube.svg")
print(plan["digest"])
```

固定设计基准逐字段注明原因，例如 `fixed={"0.xmax": "与外购件固定基准对齐"}`。编号从 0 开始。坐标零、计数和方向可保留。常用轮廓可直接用 `create_polygon_sheet`、`create_polygon_prism`、`cut_polygon`，提前建好曲线组，传局部名称和当前 WCS 中的 XY 顶点。参数表达式的自交、实际间隙及极值工况仍按预览和原生结果核对。

几何每阶段在 `expect.solids` 中列关键实体的材料、体积，或在 `inspect.sample_points` 中给出带 `id`、`solid`、`point` 的点，并在 `expect.sample_points` 中按顺序填写 `{"inside": true}` 等条件。离散端口同时提供 `inspect.discrete_port_ids` 和以字符串编号为键的 `expect.discrete_ports`，核对端点和阻抗。缺原生查询的端口在 `unverified` 写明待查项。材料阶段核对建材回执，成体后查实际赋值。

## 执行与纠错

在[原会话](../../skills/cst-sessions/SKILL.md)中使用已有的 manager、会话 ID 与凭据。下例适用于可丢弃的过程草稿。`reviewed_digest` 取自审阅时保存的摘要。先检查原任务，避免重复启动。

```python
from tpc_service.sessions.tasks import start_build, task_status

receipt = start_build(manager, session_id, credential, "cube_build", plan,
                      reviewed_digest=reviewed_digest, recover_draft=True,
                      source=generator_path, generator="generate")
report = task_status(manager, session_id, credential, "cube_build")
```

- 各阶段串联原操作 ID，检查保存摘要、重建与指定的原生读回。纯设置按消息队列验收。检查 `status`、`attempts` 的 `unverified` 及停止原因。按原生能力另查设置。计划执行止于建模。
- 提交前出错直接修生成器。已保存且可原位修正的改参使用 `set_parameters`，随后检查变化。读回差异保留原标签供定位。计划外的专用操作和续改仍按同一阶段规则进行，使用 `review_parameterization` 检查显式输入。
- 仅为可丢弃草稿启用[无人值守恢复](build_recovery.md)。`generator_path` 为实际 Python 生成器绝对路径。历史写坏且原任务明确失败，先关旧标签并核实。Codex 根据 `needs_repair` 的[实际报错修改源码](task_cli.md#报错后修改源码)，用 `resume_task(..., repair=plan, repair_for=failed_job_id, repair_note=diagnosis)` 逐次接续。动态修订按进展判断，复用原 worker 与 DE。保持预览、导入、参数、材料及验收要求，执行者核实设计一致。实质变更重新预览。超时或状态未知时查原任务。
- 成功工程留在原会话。收尾按[工程生命周期](../../skills/cst-project-lifecycle/SKILL.md)清理过程文件。退出空 DE 用 `close_project` 加 `release_if_empty=true`。关闭整个会话用 `close`，以原进程退出回执为准。

## 后续任务

若用户要求仿真，按[仿真技能](../../skills/cst-simulation/SKILL.md)核对已有数据、求解设置、运行与收敛。按[场路交接](cosimulation_handoff.md)选择同项目 CST 原生块或 ADS 网络，核对同一工况、端口顺序、频率覆盖及参考阻抗。`handoff.json` 使用 `review_handoff` 的命名参数。后续扫参、优化、结果读取、图表与交付按[技能索引](../../skills/README.md)选择。
