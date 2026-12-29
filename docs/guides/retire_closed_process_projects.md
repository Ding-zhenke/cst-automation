# 已关闭过程工程的显式退休

close_project 默认关闭 working 工程后保留登记；temporary 原规则会退休。
对已完成交付、标签已经关闭、仍为 working 的过程副本，现在有显式退休路径。
它只改变所属会话登记，不删除文件，不打开标签，不连接、保存或关闭 DE。

## 调用前核对

所属会话先核对正式交付及配套资源/依赖完整，不再依赖待清理的过程工程；保留用户要求
的参考和其他任务数据。确认没有正在执行、排队或未知任务，DE 空闲且没有未处理弹窗。
这些现场/交付事实由调用方审阅，API 不以文件存在或摘要相同自动证明交付通过。

退役对象须已通过所属会话正常 close_project 关闭/保存，tab_closed=True 且没有缓存句柄。
若尚未关闭，先用原默认关闭操作，审阅关闭回执，再提交显式退休；retire=True 不代替
原生关闭，也不会为退休重开工程。已删除或保存摘要变化的活动登记不得强制退休。

## 明确请求

沿原恢复引用，在同一会话用新的 request_id 提交退休操作 `close_project`。从该项目登记的 `saved_digest` 取保存摘要，与磁盘文件核对，原关闭 job 提供保存和标签关闭的回执。提交参数如下。

```json
{
  "project_id": "process-model",
  "retire": true,
  "expected_digest": "填写与磁盘一致的项目登记摘要（64位小写SHA256）",
  "review_note": "正式交付及依赖已经独立核对，此过程副本不再使用；标签关闭"
}
```

摘要占位文本不是有效请求；必须使用实际预期摘要。通过 `SessionManager.submit` 或 sessions CLI `submit --operation close_project --params-file ABS.json`。
使用新的明确退休 request-id/operation-id，不修改过去的关闭 job；相同退休请求按现有机制去重。

API 核对：登记 project_id 和当前会话归属；规范绝对路径位于当前
work/sessions/<session>/projects/<project_id>/ 内的 .cst；请求、登记与磁盘摘要相同；
已登记保存/关闭；session ready，无未知任务/启动意图/已知弹窗/关闭请求，无其他
queued/running/needs_reconcile job，无目标缓存句柄，且没有其他登记共用该文件（含别名）。
路径中的跳转不得逃逸过程目录。外部正式工程不属于这个显式退休入口。

会话自动检查队列，回执 idle_verified=False。API 不查询 DE 的原生打开列表，
tab_closed 依据既有关闭登记，不是本轮新取得的原生关闭证明。调用方仍须按生命周期规范
核对真实打开列表；不为元数据退休启动、接管或重新连接环境。

registry.lock 串行化队列检查和登记变更，防止新任务在检查与移动之间被接受。
成功仅将同一项目从 projects 移至 retired_projects，保留原 lifetime/saved_digest，
增加 retirement_review（摘要、审阅说明、兼容字段、关闭证据来源、当前 job ID 和时间）。
已有退休登记可按同一摘要幂等返回，不重写审阅记录；调用方后续删除文件不使该回执失效。

## 回执与后续清理

应核对 retired=True、already_closed=True、tab_closed=True、saved=True、
environment_closed=False、files_deleted=False 和 saved_digest。该回执不验证正式交付内容，
也不允许泛化删除。原失败/关闭 job 保留，不将退休视为几何、求解或数据验收。

然后由所属会话严格核对待删绝对路径、归属、正式工程排除、配套目录和依赖，再按既有
生命周期规则删除这个过程文件及同名资源。API 自身不删除、移动、覆盖或建立备份。
运行或未知状态仍保留现场，不用改 session.json、把 lifetime 偷换成 temporary 或手动
删除活动登记来绕过流程。更新代码及插件不热刷新当前 worker，加载由所属会话在空闲后负责。

## 显式外部 working_path 的管理端退休

0.4.11 起，最后一个标签用 `release_if_empty=true` 关闭后，管理端也接受原生 `exit_verified` 回执。要求回执含释放的进程身份且会话已无登记 DE。退出证据在原关闭回执中，退休本身只更新登记。

同一任务曾以 `authorize_working_path=True` 登记外部过程工程时，先通过原 `close_project` 完成保存和原生关闭。使用原会话引用调用独立管理端接口，沿用已关闭的 `working` 工程登记。提供实际完成原生关闭的最新成功 job ID。

```python
receipt = manager.retire_closed_working_project(
    session_id, credential, project_id,
    working_path=closed_project_path, expected_digest=saved_sha256,
    close_job_id=native_close_job_id,
    confirm_tab_closed=True, confirm_process_project=True,
    review_note="用户已确认此过程工程可清理，正式交付与依赖已核对，标签已关闭",
)
```

管理端在注册表锁和会话状态锁下核对凭证、`ready` 状态、队列、未决任务及弹窗诊断，并匹配原路径授权、磁盘 SHA-256 与原生关闭回执。检查同一注册表根下其他工程、源文件和待处理的路径声明。待退休文件及同名配套目录内的链接、硬链接和重解析点需单独处理。原生关闭回执来自原 job，会话自动检查队列，标签仍关闭需按现场证据核对。

回执含 `retired=True`、`files_deleted=False`、`close_job_id`、`saved_digest`、工程路径和同名配套目录（若存在）。原关闭 job 保留，退休登记留存其摘要及审阅说明。相同参数重试可取回既有退休回执。接口只修改所属会话登记，当前 worker 无需升级或重启。后续清理由所属会话按已核对的路径、保留项和外部依赖另行执行。

若会话已有 `needs_reconcile`、首个监测失败、未知操作或原生关闭证据不足，先按所属会话流程核对现场并处理原异常。退休入口保留原错误和回执。
