# 新建 MWS 草稿的无人值守恢复

0.4.1 的[后台任务](task_cli.md)会持续跟踪已提交的每个步骤。参数读回完整、保存基线匹配且发现参数偏差时，按原计划原位修正一次并复查。Codex 通过 `--follow` 跟踪，收到 `needs_repair` 后[根据实际错误修改生成源码并接续](task_cli.md#报错后修改源码)。后台已在跟踪时使用 `watch`，避免额外发起恢复。以下为单个 job 的底层接口。

在许可宿主、原会话的解释器中，通过[后台启动器](../../skills/README.md#执行环境)运行。
跟踪器沿用已提交的任务和原 worker。仅在本次新建、可从代码重建且已获准放弃
未保存修改的草稿上启用自动处理。对正式工程、导入工程和求解任务沿用默认只读跟踪。

```python
from tpc_service.sessions.build_recovery import wait_build_job

job = wait_build_job(manager, session_id, credential, job_id,
                     timeout=600, recover_draft=True)
print(job["status"], job["recovery"])
```

函数保留原始任务状态，返回副本中的 `recovery` 提供处理证据。

| `recovery.action` | 后续动作 |
|---|---|
| `succeeded` | 核对该阶段所需的保存和读回结果，再推进依赖步骤。 |
| `discarded` | 原任务为 `failed`，`discarded=True`。根据报错改正建模代码，用新工程 ID 和新请求在同一 DE 重建。 |
| `timeout`、`discard_pending` | 原调用或关闭回执仍待核实。用原 job ID 再跟踪，已有的关闭请求沿用原回执。 |
| `review_dialog`、`review_required`、其他失败 | 按原任务诊断及[弹窗规则](cst_dialogs.md)定位原因，先核对当前状态和证据。 |

跟踪器核对会话、任务、原生进程及所有者的 PID 和创建时间。对当次调用唯一的
[History Error](cst_dialogs.md#qt-history-error-的显式确认)，由定向 API 核对完整正文、
按钮与窗口身份。每个任务在会话目录 `build_recovery/<job_id>.json` 独占记录一次
调用意图和操作前快照。确认结果见 `recovery.acknowledgement`，随后继续跟踪原调用。
遇到保存选项、额外弹窗、身份变化或确认结果未知时保留现场。

收到明确失败回执后，由已有[草稿关闭流程](../../skills/cst-sessions/references/project-lifecycle.md#放弃失败草稿)
检查原始工程、摘要、空闲状态和目标标签。原 DE 保持可用，磁盘文件保留给交付后的
[生命周期清理](../../skills/cst-project-lifecycle/SKILL.md)。超时按秒计，仅用作轮询预算。
本入口的验收使用离线任务与模拟窗口。
