# 采样、参数绑定与结果验收

| Physical sampling need | Native specification |
|---|---|
| Geometry, bias or narrow-range search at equal differences | `{"mode":"linear", "start":lo, "stop":hi, "samples":count}` |
| Positive conductivity/lifetime/loss across orders of magnitude | same descriptor with `mode="logarithmic"` |
| Exact reference states, irregular values, zero, switches | explicit finite number list |

These descriptors are values in a parameter-name mapping. They retain native
linear/logarithmic mode via `AddParameter_Samples`, rather than expanding every
range into arbitrary points. `samples` counts both endpoints, not intervals;
logarithmic bounds must be positive. Zero plus a logarithmic range requires a
separate zero-state sequence or an intentionally discrete list including zero.
Do not silently drop zero or change its physical meaning.

`configure_sweep(sequence_name,parameters,replace_all=False)` validates the whole
mapping before a single history entry. `configure_discrete_sweep` is the legacy
point-list-only interface. Low-level `add_sweep_parameter_samples` exposes a
boolean logarithmic flag; prefer the complete mapping for reviewable studies.
Avoid old `configure_parameter_sweep`: it mixes configuration and execution and
uses legacy unsupported sequence commands. Run only through the explicit,
reviewed execution path after the authorized scope is known.

Axes in one sequence form a Cartesian product; separate sequences are independent
experiments. Count the product per sequence and sum across sequences. This API
does not promise zipped/simultaneous axes. Review combinations, baseline/reference
states, geometry validity at extrema and intended outputs before submission.
Current software bounds are 100 axes, 10000 points per axis and 1000000 cases per
sequence; these are input limits, not an affordable compute budget. Use coarse
then focused sampling when warranted; do not launch that extra work implicitly.

Check that the swept parameter actually drives the model: material conductivity
must reference the conductivity parameter, and geometry dimensions must retain
the intended formulas. A parameter table entry alone does not establish binding.

Choose mesh/frequency settings using
[cst-mesh-frequency](../../cst-mesh-frequency/SKILL.md). Separate frequency solves,
mesh adaptation and parameter cases; estimate electrical size/cost first. Do not
assume a mesh remains adequate after a geometry or material-state change.

Check the current parameter names and dependencies, explicit sequence replacement,
native ranges/counts/log flags and resulting total cases. `replace_all=True`
deletes existing sequences; use only when replacement is intended. Corner checks
reuse the project and restore baseline values. Retain a single final project,
necessary paired data and modeling/configuration Python with clear server
instructions. Unknown native readback stays unverified; offline tests, native
configuration, completed runs and numerical convergence are separate evidence.
When acceptance requires retained native history, check two different geometric parameter combinations
in the same project: all four complex S leaves, each state's positive 3D Run ID
and actual stored parameter combination, then save, close and reopen and repeat
the reads. Keep exported complex data and logs; same-state reruns can overwrite an ID.

## 单工程启动示例

在所属会话提交以下两个独立操作。核对原工程参数单位为 µm，已审阅端点，端口和去嵌公式联动。
先查已有配置与在途任务。以下配置适用于尚未设置此序列的工程，序列与请求 ID 在本次工作内稳定。

```python
config = manager.submit(session_id, credential, "feed-config", "configure_sweep", {
    "project_id": project_id, "stage_id": "feed-length-v1", "sequence_name": "FeedLength",
    "parameters": {"FeedLen": {"mode": "linear", "start": 50, "stop": 150, "samples": 3}},
    "replace_all": False,
})
```

跟踪原配置 job 至成功，核实保存摘要、启用序列和总工况。仅准备服务器扫描或只配置时到此结束。
CST 会启动所有启用序列，配置 job ID 用于校验保存基线，无法单独选择序列。保留其他序列时
核对实际执行范围，未经授权不得清空配置或多跑。已获运行授权后核对所属 worker 具备
`native-em-parameter-sweep-v1` 和 `sweep-config-job-v1`，使用最后一次成功配置的 job ID。

```python
run = manager.submit(session_id, credential, "feed-run", "solve", {
    "project_id": project_id, "sweep_config_job_id": config["job_id"],
})
```

运行库自动选择 `mode="native_parameter_sweep"`。已有独立、已审阅的原生配置在仅具备前一项
能力的兼容 worker 上可显式传该 mode，先核实运行库支持、同工程保存基线和完整序列。
普通 `solve` 默认只执行单次 EM。旧 worker 缺少原生启动能力时按原会话升级流程处理；
已绑定受保护工作流时按原合同逐点 `set_parameters` → 核验 → `solve`，保留工程绑定。
单次 EM 的频率扫描和 Design Studio 电路扫描各走对应入口。

对照 50、100、150 µm 的实际存储参数与正 Run ID，按参数匹配，核对每点完整复数矩阵、
端口、频轴和日志。先查缺失、重复或超出预期的组合，再决定如何接续。
