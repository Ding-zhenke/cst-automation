# 多对话 CST 持久会话

工程复用、临时标签关闭和最小交付遵循
[工程复用](../../skills/cst-sessions/references/project-lifecycle.md)和[工程交付与清理](../../skills/cst-project-lifecycle/SKILL.md)。
`close_project` 只保存并关闭一个登记标签，正式 DE 保留；临时工程关闭后转入
`retired_projects` 审计记录。建模完成且正式工程及配套数据核验完整后，关闭、退休并
删除本任务的过程工程（包括未标记 temporary 的 model.cst），保留正式交付、未完成任务
及最小审计记录；清理不是关闭整个 DE。扫描配置使用 `configure_sweep`，只读原生检查使用
`inspect(native_readback=true)`，核验报告不进入可重播的几何历史。

每个对话使用独立恢复引用、独立 worker、独立 CST DE 和独立工程目录。首次真实操作
启动 DE，后续复用。回复结束、停止等待、客户端断线都不关闭 DE。只有明确 close 请求
才在已接受任务完成后保存并释放。源码讨论和预览不用启动。

## 直接使用所属会话 CLI

在本仓库 PowerShell 使用 `.venv\Scripts\python.exe`。本机 CST 需要访问宿主许可证。
通过 Codex 命令工具提交真实 CST 操作或恢复原生 worker 时，首次及后续调用均指定
`sandbox_permissions="require_escalated"`。仅登记恢复引用或读取已保存的回执可在沙箱内完成。
首先为当前对话选择一个新的
UUID 文件名，保存其绝对路径供本对话持续使用；不要每轮换文件，也不要所有对话共用
一个 reference.json。首次分配后记下引用路径，后续命令复用该路径。以下 CLI 示例列出参数；Windows 非交互调用使用[后台启动脚本](../../skills/keysight-ads-simulation/scripts/invoke_hidden.ps1)。

```powershell
$sessionRoot = (Join-Path (Get-Location).Path 'work/sessions')
$conversationRef = (Join-Path (Get-Location).Path ('work/conversations/' + [guid]::NewGuid().ToString() + '.json'))
$hidden = (Resolve-Path 'skills/keysight-ads-simulation/scripts/invoke_hidden.ps1').Path
$py = (Resolve-Path '.venv/Scripts/python.exe').Path
$sessionArgs = @('-m','tpc_service.sessions','--root',$sessionRoot,'--reference',$conversationRef)
& $hidden -Executable $py -ArgumentList ($sessionArgs + @('ensure'))
```

ensure 原子保存恢复引用，不打开 CST。中断 ensure 后使用原文件重新执行；不要另建
绑定。引用含本机会话凭据，不提交、不复制给其他对话。若丢失引用，找回该对话之前
记录的路径；服务不会凭窗口标题或 cwd 猜测目标。

把明确参数保存为 `work\create-project.json`：

新器件默认使用下面的 `create_project` 从空工程开始，复用经审查的建模代码而非旧
`.cst` 模板。`import_project` 用于要求续改/恢复的已有工程或确需保留的工程内容。
创建后各阶段、同拓扑扫参和中断恢复继续使用同一 project_id，不反复新建空工程。

```json
{"project_id": "model-main", "project_type": "MWS"}
```

```powershell
& $hidden -Executable $py -ArgumentList ($sessionArgs + @('submit','--request-id','create-model-main','--operation','create_project','--params-file',(Resolve-Path 'work/create-project.json').Path))
& $hidden -Executable $py -ArgumentList ($sessionArgs + @('status'))
& $hidden -Executable $py -ArgumentList ($sessionArgs + @('job','--job-id',$jobId))
```

将上例的 `$jobId` 设为提交回执返回的实际任务 ID。submit 只表示任务已持久接受；以 job 的 succeeded 和 result 判断完成。查询不提交第二次
工作；提交回执丢失则用原 request-id 和原参数重试。request-id 或 operation-id 相同而
内容不同会被拒绝，不能“换个 request-id 再试”来绕开不确定状态。

## 操作与阶段

| operation | params |
| --- | --- |
| start | `{}`，仅验证/复用空 DE |
| create_project | project_id，project_type=MWS 或 DS |
| import_project | project_id，源 CST 工程的绝对 source_path；只首次复制 |
| inspect | project_id；未知状态返回持久现场信息，不冒充原生读回 |
| set_parameters | project_id、values 参数字典；使用 app.update() 并读消息。当前 update 调用 RebuildOnParametricChange(False, False)，后续 solve 不再追加重建；事先保全需要的结果 |
| history | project_id、稳定 stage_id、name、完整 vba、preview_digest |
| solve | project_id，可选 note；使用现有 run_checked |
| circuit | project_id、kind=build/solve/study、settings=原 circuit handler 参数 |

history 用于通用 CST 历史块，VBA 是受信任用户代码，并非隔离的脚本执行沙箱。提交前
先按真实参数出几何预览并等用户审阅；preview_digest 为该 UTF-8 VBA 的 SHA256，仅
绑定已审阅输入，不能作为“已获用户审批”的证据。每个依赖阶段使用稳定 stage_id；
重复同阶段返回原任务。可用 depends_on 列出前置 operation_id，只有前置 succeeded
才执行。输入变化时显式建立新的阶段版本并更新下游依赖，不自动清空或重建全模型。

工程保存在 `<sessionRoot>/<session_id>/projects/<project_id>/model.cst` 和同名结果目录。
同名源工程也不会混用；持久模式不开放跨会话就地写入。后续操作明确使用 project_id，
手工切换 CST 活动标签不能替换目标。不要同时用旧临时工具或独立 setup() 操作该工程。

## 中断恢复

```powershell
& $hidden -Executable $py -ArgumentList ($sessionArgs + @('resume'))
```

- worker 尚存：接回原队列，任务继续；不因等待超时重跑。
- worker 丢失：新 worker 取得独占锁；存活 DE 按 PID、启动时间、可执行路径精确重连。
- DE 确认退出：下一次操作创建新一代 DE，打开原工作工程，不再导入源工程。
- 保存检查点与输入指纹、磁盘摘要完全对应：恢复完成回执，不重放历史。
- 其他未完成写入或 DE 创建回执缺失：needs_reconcile，后续写入被阻止，先核对现场。

`job-index.json` 缓存请求 ID、操作 ID、序号及活动任务。提交与取队列只枚举原回执文件名，读取缺索引的回执或实际匹配的任务。先落盘 `jobs/` 回执，再更新索引。中断留下的新回执可通过文件名补索引，活动状态和前置成功均从原回执核对。worker 进程启动时完整核对一次原回执，以恢复检查点及确认未知写入。完整 `status` 继续返回全部回执，按任务轮询使用 `job --job-id`。

`status` 从原子发布的会话记录验证凭据并读取状态，再逐个读取原子发布的历史回执，不持有 `state.lock`；`resume` 启动前的状态检查和启动过程仍使用锁。返回不是同一时刻的一致快照：读取期间任务可变化或新任务可加入。恢复决策必须重新查询具体 job 和当前会话，不能以一次返回认定 worker 已完成启动、解除围栏或任务成功。worker 自身启动审计仍在锁内，其他需要锁的操作可能等待；锁等待失败应保留现场，不重复启动或清理围栏。

Windows 上，读取中的 JSON 可能短暂拒绝原子替换并返回 WinError 5 或 32。会话存储仅重试同一份已经刷盘的临时 JSON 的替换，最多等待约 0.8 秒。持续失败时保留原记录并报告替换异常。按原 job 回执、保存检查点和现场证据处理，已读到的工程结果与回执落盘分别核验。

任务开始时确认具体工程保存基线及授权范围；同一会话已有明确确认时记录并沿用，讨论或新一轮对话不使其失效。继续已授权恢复、建模或求解前仍核对身份、摘要、任务与空闲证据；出现新的未知写入、实质性基线变化或无法确定现场时按实际风险处理。

会话自动检查空闲状态，无需用户声明。旧请求的 `confirm_idle=true` 不会覆盖忙碌或未知结果。
reconcile 先检查队列。已登记的原 DE 仍存活时，由原 worker（`session-idle-v1`）核对进程身份、
打开的标签、弹窗及可用的 Model3D 状态。旧 worker 缺少能力时按原会话交接，不能用手动声明绕过。
`last_resolution.idle_check` 区分仅查队列与检查打开的标签。无 Model3D 的标签标记为
`no_model3d`，EM 状态不能证明 DS 全序列空闲，故保留 `idle_verified=false`。

恢复失败不能回退到 connect_to_any。若需现场核对，读取 status、具体 job 与
runtime_diagnostics 中实际弹窗的标题、正文、按钮及所属 PID。reconcile 用于核对已保存基线与指定未决写入。CLI `reconcile --review-file ABS.json`，内容包括 review_note、全部
project_digests，以及 `resolve_job_ids`（要解决的具体任务 ID 列表）；未知 DE 创建另需完整 environment_identity 或
confirm_no_environment=true。它只记录经审阅的保存基线，仅指定任务标 resolved，其他 failed/blocked 保持原状，
首次创建失败且没有落盘的工程意图可以在核对后用 abandon_projects 显式放弃；此操作
不能删除已保存工程，也不能接管其他会话已占用的环境。
不认证几何/求解、不重放任务。blocked 阶段如需继续，必须在核对后使用新的阶段 ID。

## 已返回保存的电路任务与证据不足

`circuit` 的 `kind=solve / operation=run_task` 分别记录 project、run_token、submitted、
execution_returned 和保存时 saved_digest。叶任务没有写新日志时，求解结论仍可为 unverified；
这和调用是否返回、是否保存是两条独立证据线。同一登记工程/任务/运行身份及保存/磁盘摘要
一致，且原会话 ready、没有未知任务/启动意图/弹窗失败时，失败 job 保留完整原 outcome、
execution_state=returned_saved、review_required=true，session 维持 ready。

这不将 job 提升为 succeeded，也不认证数值、工作点、收敛或新曲线归属。调用方先审阅本轮
证据再决定后续依赖阶段；不能按 session ready 自动跑整个任务树。未返回、未保存、摘要
不一致、其他操作或原有 needs_reconcile 保持围栏；不自动改历史任务、不自动 reconcile。

更新源码不刷新已存活 worker。所属会话确证 SDK 调用已返回、DE 空闲、无 running/queued
任务与未处理弹窗后，仍须有防止新任务竞态的安全停止机制才能主动退出 worker；
协作升级的适用范围和限制见下文。若 worker 已经退出，可用本仓库同一 `.venv`、同一 root/reference
执行 resume。保留原 DE/PID/创建身份、工程及恢复引用，不关闭 CST、不复制/重算任务，
不要启动第二个 worker 抢占仍被持有的锁。resume 校验原环境身份并重新连接；它不会因本次
补丁自动解除既有 needs_reconcile。旧任务缺少新增返回回执时，不能用曲线存在或新版单元
测试补写证明；历史围栏的处置属于所属会话独立的有审计恢复，不是逐轮数值审批。

新 worker 宣告 `cooperative-worker-upgrade-v1` 后，可用 CLI `begin-worker-upgrade` 原子冻结新任务并请求协作退出，再重复调用 `finish-worker-upgrade` 等待旧进程退出、新 worker 启动并解除冻结。中断可继续 finish；未确认的阶段保持冻结。该接口不关闭 DE、工程或重放任务；当前只在 fake 后端测试，原生只允许已确认 DE 不在运行的情况，活 DE 的退出保留尚未验证。旧 worker 不支持协作退出，在冻结前拒绝；没有已验证的无强杀兼容退出方式。单次空闲检查不能证明随后强停无竞态，不擅自结束旧进程或 DE。

### 同一 DE 接续与 EM 历史验收

1. 所属会话先暂停提交，等原任务到可审阅的终态。核对无排队、运行和未知写入，确认 CST 空闲且没有需答复的窗口。记录原 worker 与 DE 的 PID、创建身份、已登记工程路径和保存摘要，保留结果归档。旧任务若有围栏，先独立审阅其证据。
2. 如果原 worker 已退出并释放锁，使用同一个 `.venv`、root 和私有 reference 执行 `resume`；主动升级仅在上述能力和限制内使用协作接口。核对新 worker 身份、原 DE 身份及工程路径一致，然后在所属会话执行已登记目标的只读检查。若 DE 身份、保存摘要或标签不符，停在现场核对阶段。
3. 记录续跑前目标工程的正 3D Run ID 基线。用两个连续且参数不同的已授权几何工况，分别调用 `set_parameters` 和 `solve`，保存后读回。核对新任务的 `worker_runtime` 指纹和几何回执 `rebuild_mode="parametric"`；当前封装调用 RebuildOnParametricChange(False, False)，旧 worker 以其加载代码为准；回执本身不能证明历史曲线留存。每组同时记录原生完成日志、保存摘要及实际参数。
4. 第二组保存后，从同一工程的全部所需 3D S 参数叶枚举共同正 ID，逐 ID 核对实际存储参数、复数曲线和频轴。两组须可同时读回，只有 `[0, 1]` 或两个日志均写 Run ID 1 时，仍未证明不同几何的历史保留。Run 0 和最大编号不能代替参数匹配。在另一个获准的空闲点保存关闭重开，重复读回以验证重开持久化。

## 明确关闭

```powershell
& $hidden -Executable $py -ArgumentList ($sessionArgs + @('close','--request-id','close-conversation-a'))
```

关闭前已接受的任务按序完成；新任务被拒绝。不强杀求解。close_failed 保留环境与错误，
需现场核对。正式工程、未完成工作和最小审计日志保留；已完成用途的过程副本按工程
生命周期清理。已明确关闭的绑定不自动重开，后续新绑定可以导入保留的正式工程。CST 崩溃、用户手工关闭或系统重启无法保证进程永存；恢复以最后保存为界。

## Python 与 CLI 共用身份

`SessionManager` 和 CLI 显式传入原 root/reference 及会话凭据，不设置进程内“当前会话”。
服务验证绑定凭据，不能自行认证真实聊天归属；每个对话保留自己的私有引用，
新对话/分叉默认新建绑定。完整签名由[离线 API 发现](api-discovery.md)查询。

只持有 request ID 时，使用 `request --request-id ORIGINAL` 或
`SessionManager.request_status(session_id, credential, request_id)` 查原回执，不启动 worker。
`submission_state=not_found` 不证明可安全重提。客户端失败中的结构化
`details.stage/submission_state/request_id/job_id/next_step` 与原回执共同决定恢复；
未知提交先查现场，不能更换 request ID 重放。

## 启动权限与证据

执行原生操作时，使用在经批准的沙箱外宿主上运行的所属服务和 worker。
worker 继承启动环境；固定解释器、工作目录和隐藏控制台都不会改变其许可证访问权限。
已接受任务遇到启动失败或断线时，先保留诊断、检查原 job 和 worker 身份；确认 worker
丢失后，在同一宿主使用原 root/reference 执行 `resume`。不得以换环境为由重交未决操作、
借用其他 DE，或通过临时目录、Explorer、计划任务绕开审批。求解仍须在原工程授权范围内。

`--backend fake` 仅用于离线演示；不构成原生读回或求解证据。2026-10-27 空 DE 实测
覆盖双环境、跨客户端保留、worker 丢失重连原身份与独立关闭；未执行实际几何或求解。
验收边界以 `docs/VALIDATION.md` 为准。


恢复时，如果同一已核实 DE 中的已保存工程标签已关闭，可复用匹配的既有 `last_resolution`，或在 ready 且无未知任务/启动意图时复用该工程的原始 `adoption_review`（登记路径、授权路径和保存摘要均一致）。无匹配确认或摘要变化仍拒绝；不接管其他会话、不搜索活动窗口，也不重放建模。该规则不适用于会丢弃内存改动的 `reload_project`。


`set_parameters` supports `expressions` alongside `values` to pass UTF-8 parameter descriptions directly to the existing Python `app.para(..., expression=...)` API. Expressions here are descriptions; executable CST formulas remain in values.


## Python API 建模阶段

`model_api` 操作把审核过的 `calls=[{method,args,kwargs}, ...]` 直接分发给持久会话拥有的 `cst_solver.setup`。静态白名单禁止任意代码、动态导入、求解和关闭工程。每阶段携带 stage_id 和规范JSON calls的SHA256 preview_digest；先检查全部方法签名，再按序调用，完成后原生重建、保存及写检查点。底层API内部生成VBA是库实现细节，不再由调用方拼接整个模型的VBA。该路由的离线fake只记录调用，不伪装实机执行。

初始建模可在同一批 `calls` 中先通过 `setup.para(name, value,
log_flag=0, expression='')` 创建参数，再用参数表达式创建实体。参数调用必须使用
`log_flag=0`；会话在整批结束时统一重建和保存。后续参数改值使用独立的
`set_parameters` 阶段，遵守已绑定的工作流范围。

参数使用 `set_parameters` 的 values 与 expressions；说明优先中文，公式保留原值。旧历史若写死说明，会在重建时覆盖前置说明，所以会话在重建成功后通过现有描述接口恢复本次说明再保存。新工程应从参数API开始，不在历史中写死另一份参数说明。

## 已关闭 working 过程副本退休

使用[显式退休](retire_closed_process_projects.md)处理已关闭、已完成用途但仍在活动登记的本会话过程工程。close_project 的 retire=True 需保存摘要、现场空闲确认与审阅说明；不触碰 DE 或文件，默认关闭行为不变。

## Schematic History 部分写入后回退一个标签

原生 VBA 错误响应表示这次调用已以异常返回，报错语句之前的参数和元件可能留在内存。新的失败回执用 `completion_evidence.schematic_call_state=returned_native_vba_error` 记录这一事实，仍保留 `needs_reconcile`。旧回执只有在完整错误格式、原任务、阶段和当前围栏一致时可使用同一路径。仅有 `RuntimeError`、磁盘摘要相同、超时或连接断开，无法确认 VBA 已结束。

由拥有该工程的会话确认实际空闲后，通过 `submit --operation recover_schematic_history` 或 `SessionManager.submit` 提交。每次提交使用新的操作 ID，重查回执沿用原 request ID。先用 `action="inspect"` 读取指定参数和元件类型，空值表示所请求对象在当前标签中未找到。

```json
{
  "action": "inspect",
  "project_id": "reviewed_project",
  "failed_job_id": "job-original",
  "expected_digest": "<已登记保存点的64位小写SHA256>",
  "parameter_names": ["example_parameter"],
  "block_names": ["example_block"]
}
```

获准丢弃目标标签的**全部未保存更改**后，保留 `project_id`、`failed_job_id`、`expected_digest`，改为 `action="rollback"` 并加 `confirm_discard=true`、具体 `review_note`，省去两个查询字段。工作进程验证当前围栏指向同一失败回执、登记与磁盘摘要一致、无其他运行或排队任务，并按已记录的 PID 与创建身份借用目标标签。真实阻塞窗口、未知前序写入或有锁存监测失败时应停止并审阅原任务证据。

回退使用 CST Python 帮助明确规定的 `Project.close()` 关闭单个项目且不保存，再在同一 DE 中打开同一保存文件。关闭和打开之间重新核对 SHA256、DE 和标签清单。若关闭或打开结果不明，保留失败回执并停止。回退成功仍保留原失败任务和 `needs_reconcile`。所属会话检查回退回执和当前现场后，再走原有显式 reconcile。`.cst` 摘要检查只覆盖项目文件本身。项目配套资源、几何和求解仍分别验收。

## 首次导入与已有标签恢复检查

首次 create/import 的新登记在环境恢复之后写入，不参与旧工程缺标签审阅。已失败并复制目标的旧 import 不自动续接；按[原意图恢复路线](initial_project_intent_recovery.md)真实审阅并记录 resolution 后，沿同一 project_id 检查继续，不重导入或覆盖文件。

## 几何验证失败与原生只读审阅

已返回保存的几何验证失败与未知写入分别记录。对旧几何错误围栏可显式请求[受限只读检查](geometry_validation_review.md)，取得参数/实体证据但不清围栏；纯 INFO 仍不认证外部依赖或几何通过。


## 接受已审阅的外部保存

登记摘要与磁盘不同且会话仍 ready 时，普通写入继续拒绝。经授权核对原有空闲标签、
保存文件和完整参数后，提交新操作 `accept_saved_baseline`，而不是制造失败再 reconcile。
它只借用原 DE 内已打开的同路径标签，不打开/关闭/保存/重建/求解工程；不启动或重启
worker。原 worker 必须已具备 `reviewed-saved-baseline-v1`，否则明确拒绝。
维护安装本身不切换正在使用的 worker；由所属会话另行安排已授权的安全升级。

通过原 `SessionManager.submit`、CLI `submit --operation accept_saved_baseline --params-file ABS.json`
调用。精确字段：

| 字段 | 内容 |
|---|---|
| project_id | 原所属会话登记的工程 |
| old_digest / new_digest | 旧登记和当前磁盘文件的完整小写 SHA-256，必须不同 |
| environment_identity | 当前登记的完整 pid/started/image 对象，不能只给 PID |
| expected_parameters | 原生全部参数名到 `{value: 有限数值, expression: 精确表达式字符串}` 的映射 |
| expected_blocks | 原生全部 schematic 块名到实际类型的映射 |
| expected_block_properties | 已审阅块名到 `{属性名: 数值或字符串}`，可用于源/负载阻抗；没有相关条件可为空对象 |
| review_path / review_sha256 | 已实际审阅的 JSON 报告绝对路径和完整摘要 |
| review_note / authorization_note | 审阅范围、结果，以及用户授权依据；不能编造授权 |
| confirm_saved_tab / accept_external_save | 两项均须显式 true，分别确认原标签与已保存基线一致、接受此次外部保存 |

提交前和执行时检查 ready、无其他活动/未知任务、无启动或关闭意图、无诊断围栏、
原 worker 与 DE 身份、登记/磁盘/报告摘要及工作流版本。只借用原已开标签，读回全部
参数/表达式、块类型和所列属性，核对既有 EM 断言；结束前再读一次，防止审阅中变化。
受工作流约束的参数必须仍等于现有目标值。本入口不扩大允许范围，也不接受未授权
的外部改参；成功后如需调整批准的扫描范围，另用原 bind_workflow 版本检查接口。

会话自动检查原生 EM 状态，并结合任务回执判断电路进度。EM 空闲不能证明所有引擎空闲。
仍需核对无未保存编辑。参数/块核对不证明磁盘与内存整个几何模型相同。
当前若后续 HB 在其他软件执行，此入口也不会创建或启动 CST HB。

成功以一次原子状态写入保存 `baseline_acceptances` 审计、更新登记摘要，递增 EM/HB
输入代数并清空 em_receipt/evidence/network_fit/network_update；原 network_required
保留。旧任务、错误、last_error 和 last_resolution 均不改写。完整旧工作流与原生
读回在新任务回执内保留。重复相同 request_id 取原回执，不重复接受新文件。

普通只读不匹配保留 ready 和旧登记摘要；同步弹窗检查失败、监控失败或状态落盘
不确定仍保留围栏。此操作不写工程，不代表模型、原生结果、网格或求解已验收。
本轮仅离线验证，实际基线接受由所属工程按上述条件执行。

# 多 DE 与多工程：身份和路由

多个 CST Design Environment 可以同时运行，每个 DE 可以同时打开多个工程。
会话绑定的是一个 DE；通过该会话的 `project_id` 选择其中的工程。
不同会话可以绑定不同 DE，不能因为存在多个 CST 进程就判定 PID 错误。

诊断时分别标明会话引用、会话 worker PID、该会话记录的 DE PID 与目标
`project_id` / 工程路径。worker 启动器、实际 Python worker 和 CST DE 的
PID 可以不同；只有同一种身份与其记录或原生读回不符，才能说身份不匹配。
先查原会话、原任务回执、进程创建身份及该 DE 的已打开工程，不能依据进程
数量、前台窗口或其他会话的 PID 推断错误。身份无法确认时报告实际缺失的
证据，不改连任意 DE，也不新建工程代替原目标。

Windows 上，非交互会话 CLI 的首个 Python 进程由[后台启动脚本](../../skills/keysight-ads-simulation/scripts/invoke_hidden.ps1)运行。启动原生操作仍使用经批准的宿主环境。
会话管理器对新 Python worker 设置 `CREATE_NO_WINDOW` 并保留独立进程组和原有日志。CST 自身界面和需要诊断的弹窗照常显示。排查用户看到的黑框时，
记录实际启动入口和进程归属；离线子进程测试通过不证明所有外部启动入口
都已覆盖。更新源代码或插件不会热更新已经运行的 worker。
