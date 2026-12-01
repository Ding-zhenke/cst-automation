# Python 使用

先按[技能索引](../../skills/README.md)选场景，再通过[离线发现](api-discovery.md)核对安装库签名。

## 离线数据分析

```python
from cst_automation.recipes import analyze_s_parameter_file

result = analyze_s_parameter_file(
    "fake_sparams_job.csv", output_dir="work/csv-report",
    metric="S1,1", threshold_db=-10.0, criterion="below",
)
print(result["summary"])
print(result["artifacts"])
```

等价 CLI：

```powershell
python -m cst_automation analyze fake_sparams_job.csv --output-dir work/csv-report --metric "S1,1" --threshold-db -10
```

输入为已有 CSV、精确列名、GHz 频率轴、dB 判据和输出目录。可选 `band=(低频,高频)`
（CLI `--band LOW HIGH`）、`max_gap_ghz`、`resonance_kind`、`min_prominence_db` 和标题。
频率须有限且严格递增，数据须有效；线性幅值与 dB 解析沿用 `read_series_csv` 规则。
输出为源路径/SHA-256、有限长度 summary 和 JSON/CSV/HTML 产物路径，完整数组与频带在文件中。
检查源列、轴、单位和判据后再引用结果；错误按 `AutomationError.code/details` 修正源输入，
不能以示例数据替代，也不因分析成功而声称原生求解或收敛通过。

需要数组级处理时使用同一实现：

```python
from cst_automation.analysis import read_series_csv, analyze_series
from cst_automation.curves import contiguous_bands, find_resonances
from cst_automation.reporting import export_report
from cst_automation.s2p import read_s2p_groups

samples = read_series_csv("fake_sparams_job.csv")
bands = contiguous_bands(samples["freqs"], samples["columns"]["S1,1"], threshold_db=-10)
```

频率 GHz、幅度 dB；带宽按相邻采样点分段，极值按采样定义，不自动插值。
`read_s2p_groups(filepath)` 保持既有分组文本行为。保存的完整数组通常不需回传到对话。

## 所属 CST 会话

活动或已绑定工程使用 `SessionManager` / `python -m tpc_service.sessions`，沿原引用访问同一 worker：

```python
from tpc_service.sessions import SessionManager

manager = SessionManager(authorized_session_root)
state = manager.status(session_id, credential)
receipt = manager.job(session_id, credential, original_job_id)
```

原会话持有私有凭据、工程 ID、保存摘要与稳定 request/stage ID。
写入、求解和恢复按[会话指南](conversation_sessions.md)，不能改用新的 `setup` 接管该工程。
签名查询不实例化 `setup`；原生操作才加载 SDK，并使用本机许可宿主。

未绑定且已授权的单次 EM 可以按[仿真技能](../../skills/cst-simulation/SKILL.md)
调用 `setup(path)`、`app.run()`。实际日志、保存结果、数值收敛分别验收；不因 Python 返回就认定成功。

## 通用任务服务

`RunService(workdir, backend=FakeBackend())` 可离线验证队列、状态和 handler。
真实 `CstBackend` 对已有工程提供 solve；电路 handler 由 `register_circuit_handlers` 显式安装，
领域 build/study 由领域包显式注册。已有所属会话不得换成临时服务绕过所有权或工作流检查。
`RunService` 的进程内队列不保证退出宿主后继续运行；后台任务用持久 worker / 独立进程。
协议见 [PUBLIC_API.md](../PUBLIC_API.md)，旧工具逐项映射见[迁移表](mcp-migration.md)。
FakeBackend 输出是合成数据，不是真实仿真结果。
