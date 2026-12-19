# CST 后台建模任务

0.4.0 的 `cst` 命令管理一份完整的 MWS 建模计划。任务在原会话中分段写入、保存并读回，止于建模。所有命令都要求原会话的根目录、私有引用文件和任务 ID。交互终端安装本包后可以直接使用 `cst`，源码目录下等价入口为 `python -m tpc_service.sessions.task_cli`。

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

```powershell
$owner = @('-m','tpc_service.sessions.task_cli','--root',$sessionRoot,'--reference',$conversationRef)
$start = $owner + @('build','--task','cube01','--plan','plan.json','--reviewed-digest',$reviewedDigest)
& $hidden -Executable $py -ArgumentList $start
if ($LASTEXITCODE) { throw '请查原任务回执' }
```

需要正式路径时在提交前给 `$start` 增加 `--working-path` 和已授权的新工程绝对路径。需要自主丢弃失败草稿时，仅对可从源码重建的过程工程启用 `--recover-draft`。可在同一次提交中用 `--repair-plan fix1.json fix2.json` 按顺序提供预先检查过的修订计划。修订文件也由 `prepare-build` 生成，保持审阅过的设计意图。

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
| `resume --task cube01 --repair-plan fix.json` | 在 `needs_repair` 时提交一份已检查的纠错计划。 |
| `clean --task cube01` | 收尾本任务的工程，核对清理结果和 DE 退出回执。 |

关闭观察终端后，可随时对同一任务再次执行 `status` 或 `watch`。处于 `queued`、`running`、`stopping` 时，继续跟踪原任务。遇到 `needs_review` 时按[原任务接续](../../skills/cst-sessions/references/session-operations.md#接续原任务)检查最后一次操作、工程和现场。

完成的原生读回若与预期有偏差，`mismatched_readback` 指向对应 job。先核查参数和实体。确定废弃时，已启用草稿恢复的任务可以显式 `clean`。在途或状态未知的写入仍按原回执处理。

命令成功返回回执时退出码为 0，建模结果读取回执中的 `status` 与验收记录。调用失败返回 1，命令行语法错误返回 2。观察超时返回 124，键盘中断返回 130。超时和中断只结束本次命令，先查询原任务再决定如何接续。
