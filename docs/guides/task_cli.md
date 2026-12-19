# CST 后台建模任务

0.4.1 的 `cst` 命令管理一份完整的 MWS 建模计划。任务在原会话中分段写入、保存并读回，止于建模。所有命令都要求原会话的根目录、私有引用文件和任务 ID。交互终端安装本包后可以直接使用 `cst`，源码目录下等价入口为 `python -m tpc_service.sessions.task_cli`。

## 提交一次

1. 新对话先[登记一次会话](../../skills/cst-sessions/references/session-operations.md#首次绑定)。接续时使用已有引用。保留原来的 `$sessionRoot` 和 `$conversationRef`，二者都是绝对路径。私有引用文件留在本机。
2. 按[建模计划](model_flow.md)从参数源生成预览和阶段输入。下例使用其中的 `cube.svg` 和 `stages.json`。在仓库根目录用[后台启动器](../../skills/README.md#执行环境)生成 UTF-8 计划文件。实际操作使用原会话的解释器和已授权宿主。

```powershell
$hidden = (Resolve-Path 'skills/keysight-ads-simulation/scripts/invoke_hidden.ps1').Path
$py = (Resolve-Path '.venv/Scripts/python.exe').Path
$out = & $hidden -Executable $py -ArgumentList @('-m','cst_automation','prepare-build',
    '--stages','stages.json','--preview','cube.svg')
if ($LASTEXITCODE) { throw '建模计划校验失败' }
$out | Set-Content -Encoding utf8 'plan.json'
($out | ConvertFrom-Json).digest
```

3. 设计审阅通过后，把审阅时保存的摘要放入 `$reviewedDigest`。任务 ID 同时用于首个草稿的工程 ID。以下示例使用 `cube01`。原生提交时，Codex 按宿主规则指定 `sandbox_permissions="require_escalated"`。

下例为已授权丢弃的过程工程，建模文件为 `model.py`，生成函数为 `generate`。替换为实际文件和函数名。把源码、预览和计划保存在会话临时工程树外。需要正式路径时在提交前给 `$start` 增加 `--working-path` 和已授权的新工程绝对路径。带 CAD 导入的重建使用与输入文件同目录的显式新路径。保留工程时省略 `--recover-draft`。

```powershell
$owner = @('-m','tpc_service.sessions.task_cli','--root',$sessionRoot,'--reference',$conversationRef)
$start = $owner + @('build','--task','cube01','--plan','plan.json','--reviewed-digest',$reviewedDigest)
$start += @('--source',(Resolve-Path 'model.py').Path,'--generator','generate','--follow')
$start += @('--recover-draft')
$report = & $hidden -Executable $py -ArgumentList $start | ConvertFrom-Json
if ($LASTEXITCODE) { throw '请查原任务回执' }
$report.status
```

`--follow` 等待到需要决策或任务完成，返回一份 JSON。调度进程在后台执行，活跃的 Codex 负责持续观察、诊断与修改 Python。观察中断时后台仍会推进可执行步骤。独立 CLI 遇到需要改代码的错误会保存上下文并等待，重新接手的 Codex 从原任务 `status` 继续。源码关联模式始终从单份计划开始。旧脚本未关联源码时仍支持首次提交最多三份预填方案。

**启用 `--recover-draft` 后，执行 `clean` 会删除任务过程目录内的 `model.cst` 和同名配套目录，包括成功草稿。** 完成交付并核实保留文件及依赖后再清理。外部 `--working-path` 项和默认模式的成功工程在收尾时保存关闭并保留原件。

## 查询与接续

所有操作都沿用原来的 `$owner`。下例只查询一次状态。需要其他操作时，将最后的参数数组换成表中的对应命令。

```powershell
& $hidden -Executable $py -ArgumentList ($owner + @('status','--task','cube01'))
exit $LASTEXITCODE
```

| 命令参数 | 用途 |
|---|---|
| `status --task cube01` | 返回当前任务的 JSON 快照。 |
| `watch --task cube01 --interval 2 --timeout 600` | 每两秒查询一次，变化时逐行输出 JSON，最多观察十分钟。省略超时时间可持续观察。 |
| `stop --task cube01` | 请求在阶段边界暂停，等待当前操作返回。用 `status` 核对是否进入 `paused`。 |
| `resume --task cube01` | 从 `paused` 或 `interrupted` 接续同一任务。 |
| `resume --task cube01 --repair-plan fix.json --repair-for JOB --repair-note 说明 --follow` | 提交由修改后的源码生成的修订，跟踪下一次结果。 |
| `clean --task cube01` | 收尾本任务的工程，核对清理结果和 DE 退出回执。 |

关闭观察终端后，可随时对同一任务再次执行 `status` 或 `watch`。处于 `queued`、`running`、`stopping` 时，继续跟踪原任务。遇到 `needs_review` 时按[原任务接续](../../skills/cst-sessions/references/session-operations.md#接续原任务)检查最后一次操作、工程和现场。

完成的原生读回若与预期有偏差，`mismatched_readback` 指向对应 job。先核查参数和实体。确定废弃时，已启用草稿恢复的任务可以显式 `clean`。在途或状态未知的写入仍按原回执处理。

命令成功返回回执时退出码为 0，建模结果读取回执中的 `status` 与验收记录。调用失败返回 1，命令行语法错误返回 2。观察超时返回 124，键盘中断返回 130。超时和中断只结束本次命令，先查询原任务再决定如何接续。

## 报错后修改源码

1. 读取 JSON。状态为 `needs_repair` 时，核对 `repair_context` 的失败 job、诊断、失败阶段、旧标签关闭回执和 `source_location`。阶段与调用下标从零起，候选行号从一起。行号来自静态分析，循环或辅助函数可能对应多次调用。对照实际参数、上游实体、CST 消息和文件 SHA256。遇到并行改动先核对差异。
2. Codex 定位根因并编辑原 Python，运行该模型自己的离线生成步骤，用 `prepare_build` 重新生成修订计划。CLI 只读取源码作定位。原预览、参数、导入、阶段、材料序列和验收目标保持一致。逐项检查生成结果和设计意图。已有授权范围内直接继续。改设计时重新预览审阅。
3. 将实际诊断和修改写入 `$note`。下例的 `$report` 是上次返回的 JSON 对象，`fix.json` 来自这次修改。

```powershell
$fix = $owner + @('resume','--task','cube01','--repair-plan','fix.json',
    '--repair-for',$report.repair_context.failed_job_id,'--repair-note',$note,'--follow')
$report = & $hidden -Executable $py -ArgumentList $fix | ConvertFrom-Json
if ($LASTEXITCODE) { throw '请查原任务状态和输入' }
$report.status
```

4. 若再次进入 `needs_repair`，根据新证据重复以上过程。动态修订无固定总次数。若 `progress.stalled` 为真，说明同一错误再次出现或退回更早阶段。核对历次修改、原生回执和 API 语义，改用有依据的新方法并说明。旧方案、相同说明的无进展重试会被拒绝。缺少关键设计信息时仅询问该信息。
5. `needs_review` 时核对原 job 和在途状态。明确未提交的请求会记录 `submission_error` 并暂停，排除原因后按原任务恢复。`completed` 时检查 `native_verified` 及未验证项。收尾前核实交付路径及保留文件。
