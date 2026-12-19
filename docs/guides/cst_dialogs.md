# CST 弹窗检测与恢复

本任务可丢弃的 MWS 新草稿优先用[原任务跟踪器](build_recovery.md)。启用 `recover_draft=True` 后仅对身份匹配、唯一且只有 OK 的 History Error 尝试一次定向确认。其他情况按下文诊断。

建模静默约 30 秒时，先读取一次弹窗，不能把进程存活或窗口响应当成任务有进展。将 `$cstPid` 设为所属 CST 的实际进程号。仅作窗口发现时可省略 `--pid`，涉及处置前必须核实归属。旧入口 `scripts/cst_dialog_guard.py` 兼容。

```powershell
$hidden = (Resolve-Path 'skills/keysight-ads-simulation/scripts/invoke_hidden.ps1').Path
$py = (Resolve-Path '.venv/Scripts/python.exe').Path
& $hidden -Executable $py -ArgumentList @('-m','cst_solver.dialogs','--json','--pid',$cstPid)
```

快照提供 `pid`、`hwnd`、`title`、`body`、`buttons`、`text_readable`、`read_errors`。
Win32 通过有超时的 `WM_GETTEXT` 读取正文，Qt/自绘窗口尝试总计最多 4 秒的 UI Automation：
先 Control View，无正文时再 Raw View，每次最多 2 秒；补读 Text/Value pattern。
read_attempts 保留各次正文和失败。Raw View 仍无正文时保持未知，不从 Yes/No 猜语义。
`text_readable=false` / `needs_visual_inspection=true` 表示正文没有读到，必须检查实际窗口；
优先对该 PID/创建时间和 HWND 做一次[只读窗口截图](window-snapshots.md)，查看返回的 PNG；
不能把读取失败解释为没有弹窗，也不能猜测正文。只看当前显示不需要 Computer Use。
实现依据：[WM_GETTEXT](https://learn.microsoft.com/en-us/windows/win32/winmsg/wm-gettext)、
[SendMessageTimeoutW](https://learn.microsoft.com/en-us/windows/win32/api/winuser/nf-winuser-sendmessagetimeoutw)。

CST 2026 的 `Quiet/Scripting mode is active and pop up windows are blocked.` 是脚本模式状态提示。核对标题和同进程 Qt owner 后，匹配该提示正文即可标记为非阻塞的 `scripting_control`，前提是已读出的按钮与提示相符。正文读不到时，只有同时识别到 `Minimize` 和 `Switch to Interactive Mode` 这组按钮才采用同样分类。UIA 超时、截断和读取完整性仍记录在快照中，供诊断和显式按键检查。遇到不同的正文、不同的按钮或只有通用标题时，按常规弹窗规则处理。

## 脚本接入

```python
from cst_solver.dialogs import guard, check_dialogs

pid = app.project.pid  # 在执行线程取值，巡检线程不能调用 CST SDK
check_dialogs('建模前', pid=pid)
with guard('build/save', timeout=600, poll=1, pid=pid):
    model.build_all()
    model.save()
```

独立巡检线程在 SDK **尚未返回**时即向 stderr 输出 `[CST_DIALOG]` JSON，并立即 flush。
旧 `with guard(...)` 与 `from cst_dialog_guard import guard` 可继续使用。
合法长求解使用 `timeout=None`，保留弹窗检测；超时但没有弹窗单独报告为 `timeout`。
需要进程外监测时，在有权读取原桌面的宿主后台运行，使用已核实的 CST 进程号 `$cstPid`：

```powershell
& $hidden -Executable $py -ArgumentList @('-m','cst_solver.dialogs','--watch','--pid',$cstPid)
# 测试用有限持续时间：--duration 10；Ctrl+C 退出返回 130
```

线程无法强制取消阻塞的 SDK 调用。**原调用没返回前，不得重跑建模或放行后续写任务。**
默认超时只提供诊断，不杀 CST、不关闭其它会话。

## 处理规则

1. 保存步骤名、错误原文和快照，核对 `app.project.pid` 与窗口 PID。
2. 根据正文决定动作；错误/警告、参数输入、保存/覆盖均需明确判断，不能一律点“确定”。
3. 显式操作可用 `dismiss_dialogs(prefer=('OK',), pid=12345, hwnd=67890)`。
   必须指定当前窗口与完整按钮文字（忽略 `&` 助记符），不按坐标或子串匹配。
   发送有时限，操作前重查归属/文字；`clicked` 只表示消息发出，仍需确认窗口消失。
4. 关闭错误框后，读取原调用的返回/异常、修正失败步骤并验收模型；关闭窗口不等于成功。

默认不点击，也不默认选择“不保存”。自动确认须显式开启 `auto_acknowledge=True`，
且 `(title, body)` 完整命中调用方提供的 `acknowledge_messages` 白名单；还要求是单 OK 按钮的信息框。
保存、覆盖、参数输入、错误/警告不自动确认。自动确认后也保留阻塞证据，要求核查本次步骤。
Qt 的虚拟按钮无法用标准 Win32 Button 发送路径操作。已知 History Error 使用下述
受限 UIA 入口；其它窗口仍按实际证据处理，不把 `no_match` 当作已确认。

## 历史错误优先代码诊断

所属会话的 `model-build-v1` 在 3D 建模和校验期间使用 CST 的
`DesignEnvironment.quiet_mode_enabled()`，随后恢复原模式。需要输入的提示仍可能出现。
已授权建模时，关闭本次命令引起、已核对且只有 OK 可确认的 History Error 随原任务处理，
直接调用下述定向 API，无需申请 Computer Use。保留原失败，检查返回结果和生成代码。

默认尽量少用 Computer Use。先读取原会话 job 的异常、`runtime_diagnostics`、CST
消息以及目标 PID 的弹窗快照；文本和归属已完整时，不为同一信息重复截图或开界面。

1. 对 `History Error` 保存报错命令及所属 stage/request，追溯生成它的 Python/API
   或有来源依据的 VBA，并核对本机当前版本官方帮助。以
   `Method or property not found. (DiscretePort.Delete "12")` 为例，本机 CST 2026
   的 `DiscretePort` 帮助未列出 `Delete`；不能由此认定只是端口 12 不存在，也不能
   猜另一个删除方法继续试。帮助位置为安装目录下
   `Online Help/mergedProjects/VBA_3D/special_vbaports/special_vbaports_discrete_port_object.htm`。
2. 如果错误框必须关闭才能让原调用返回，且标题、完整正文、按钮、PID/HWND 已核对，
   可使用已有 `dismiss_dialogs` 指定该窗口、完整按钮文字和 `expected_message`
   完整 `(title, body)` 进行定向确认，再确认窗口消失。错误框不加入后台自动确认
   白名单；若有保存、覆盖或其它选择，按已知授权判断，不能一律点 OK。
3. 读取原调用最终返回/异常，确认现场和保存基线。原调用仍阻塞时不追加 SDK 写入。
   对已返回的本次新建草稿错误，按[放弃失败草稿](../../skills/cst-sessions/references/project-lifecycle.md#放弃失败草稿)
   关闭失败标签、修改源码并从空工程重建。其余情况按原会话恢复规则处理。
4. Qt 虚拟按钮采用下面的受限入口。正文或按钮不可读时先截图；截图不能补造 UIA
   runtime ID、控件读回或自动解除原有操作限制。归属不明时先查清进程与窗口。
   只有需要打开未显示的内容、切换页面或操作控件，且适用的程序化入口不可用时，
   才使用 Computer Use；单纯查看窗口保持截图路径。
   处理后复查原任务、CST 消息及模型，不把关闭错误框当作修复成功。

新器件用空工程和经审查的建模代码避免继承旧历史；已有失败工程不能靠屏蔽错误、
禁用历史步骤或循环点击 OK 获得验收。此流程不代表自动修复器，
也不代表该截图对应的真实工程已修复。

### Qt History Error 的显式确认

仅在已审阅错误且授权确认以让原调用返回时使用：

```python
from cst_solver import qt_history_error

before = qt_history_error.inspect(pid=owned_pid, hwnd=observed_hwnd,
                                  expected_creation_time=str(owned_creation_time))
# Review the entire snapshot against the original failure before acknowledging.
receipt = qt_history_error.acknowledge(before, authorization_note=acknowledgement_authorization)
```

仅接受精确标题 `History Error` 或 `CST MICROWAVE STUDIO - History Error`、
完整非空正文、唯一启用的 OK 和可选 Details >>。快照最多 30 秒；执行侧重新读取
进程创建身份、窗口归属、全部正文和控件，与审阅快照精确匹配后仅 Invoke OK。
额外输入控件、未知选项、文本不完整或变化均拒绝；不会选择删除、覆盖或恢复策略。
这是显式 UIA 操作，不注册自动确认，不启动 CST、不重试原调用、不改原失败回执。
返回 `action_requested` 只表示请求发出；超时后动作结果未知，先复查而非自动重试。
随后独立检查原窗口和原 job，保留失败，按既有恢复流程核对现场。
本封装仅通过离线边界测试，尚未真机验收。

### Qt 结构更新提示

重开原工程时，若所属进程显示 `CST MICROWAVE STUDIO 2026`，正文完整匹配
`Inconsistent model information. Please perform a structure update before start editing.`，
且仅有一个可用的 OK，直接使用定向 API 确认。原任务已授权继续重开并检查工程时，
关闭这条单按钮提示随重开任务一起处理，直接执行并跟踪原调用。
`list_dialogs` 显示按钮 `hwnd=0` 时，使用下面的 Qt 入口。

```python
from cst_solver import qt_structure_update

warning = qt_structure_update.inspect(
    pid=owned_pid, hwnd=observed_hwnd, expected_creation_time=owned_creation_time,
)
receipt = qt_structure_update.acknowledge(warning, authorization_note=reopen_authorization)
```

确认前由桥接进程重新核对正文、进程创建时间、同进程 owner 和 OK 的运行时身份。
执行后复查弹窗及原重开调用，再按原任务读取已保存配置。这个入口只按 OK。
CST 提示的结构更新和求解按原任务另行判断。

### Qt 停止确认的显式 Yes

0.3.69 提供 `cst_solver.qt_abort_dialog`，仅确认已经获用户授权且已发出的原停止请求：

```python
from cst_solver import qt_abort_dialog

before = qt_abort_dialog.inspect(pid=owned_pid, hwnd=observed_hwnd,
                                 expected_creation_time=owned_creation_time)
# Review the full fresh snapshot and the existing stop authorization.
receipt = qt_abort_dialog.confirm_yes(
    before, authorization_note=existing_stop_authorization,
    confirm_stop=True, source_job_id=original_solver_job_id,
)
```

只接受标题 `CST MICROWAVE STUDIO 2026`、class `Qt683QWindow`、完整正文
`Do you really want to abort this calculation?`，以及恰好三个启用的 Yes/No/Cancel。
30 秒内快照必须包含完整 runtime IDs、同进程 owner、原 PID/创建时间和 HWND。
虚拟按钮 HWND=0 不影响 UIA runtime-ID 定向 Invoke。执行进程重新读取并精确比较，
文本、owner、控件或身份改变均拒绝。未知版本/翻译/按钮/输入控件不猜测、不回退坐标。

这不是标题 Abort 的多选范围窗口，也不发送新的 abort_solver、不创建或连接 CST、
不注册后台自动回答。source_job_id 只是调用方审计关联，不证明窗口与 job 的原生绑定。
确认前须由所属会话核实原停止授权及作用域。维护开发不得调用此接口干预其他会话。

`action_requested=True` 仅表示 UIA Invoke 返回，不表示原停止调用返回、solver 停止
或整个 DS 空闲。超时后动作结果未知，先检查窗口与原请求，不自动重试。随后核对
原停止调用和原 solver job 的终态、实际日志、仍有无范围确认，以及 DS/后处理状态；
完成前不写模型、不启动新求解、不交接 worker。原监测失败和错误继续保留。
本接口仅有离线测试，主工程一次人工 Yes 不构成本公共封装的实机验收。

## 结果失效弹窗的 API 预处理

精确标题匹配时诊断分类为 `cst_results_incompatible`，仍保留 blocking 和首次
monitor failure。分类不代表已选缓存策略，也不会自动点击。不注册后台自动回答；
显式缓存选择入口见下文。确认后原调用完成及缓存内容可读验证仍是独立步骤，
不能用标题匹配、DeleteResults 或 quiet mode 代替这一链条。

`validate_model` 的 `repeated_snapshot` 仅比较前后观测是否相同，单次读取时为 null。
`message_consumption_verified` 和 `native_run_message_binding_verified` 为 false：
读取不保证清队列，相同文本不能证明是旧消息。保留完整前后原始记录；原生 INFO
也可能说明外部依赖缺失，不能因为数量重复或全部 INFO 自动放行几何。

`Results May Get Incompatible With Model` 表示模型变更将使已有结果失效。
优先在提交变更前通过 CST API 处理结果，减少对 Computer Use 的依赖。
这不是让旧结果在修改后的模型上继续有效。

先根据用户已有指令确定结果保留范围。需要保留的结果先导出或归档，并核验产物；
已有授权足够时继续执行，不重复确认。保留范围仍不明确时，再询问必要的选择。
不能因为用户要求“跳过弹窗”就默认删除全部结果。

| 已核对的接口 | 含义与限制 |
|---|---|
| CST VBA `DeleteResults` | 官方说明为删除当前工程的全部结果；不能据此保证保留结果缓存，也不能等同于弹窗中的第一项。 |
| CST VBA `AskForDeleteResults` | 有结果时显示删除结果对话框，不能用于无交互地绕过提示。 |
| Python `de.set_quiet_mode(True)` | 抑制消息框；官方明确排除需要用户输入的对话框。 |
| Python `de.quiet_mode_enabled()` | 在上下文内开启静默模式，退出时恢复原状态；同样不能保证跳过该多选弹窗。 |

静默模式的调用形式如下，`de`、`project` 必须来自当前对话已绑定的会话，
`vba_code` 是已审阅且获授权的变更代码：

```python
with de.quiet_mode_enabled():
    project.model3d.add_to_history("Reviewed model change", vba_code)
```

需要清理时，在变更前通过已核实的宏执行接口调用 `DeleteResults`；
确认目标工程及 3D/原理图上下文，不能混用两者的清理范围。
不要把结果清理本身写成模型历史步骤，也不要编造 `delete_results()` 等未确认的 Python 方法。
若要求保留缓存，先核对当前版本对应的精确接口和行为，再执行；没有证据时不声称它等价于
“Delete current and parametric results (keep result cache)”。

如果弹窗已经阻塞原 SDK 调用，先记录并处理原任务的阻塞状态；
原调用返回前不追加清理宏、不重放变更。需要界面操作时仍遵守上面的 PID、窗口和选项核对规则。
处理后读取原调用返回值/异常、CST 消息与实际状态，保留弹窗监测。

### Qt 选项的程序化处理证据

现已抽取为 `cst_solver.result_cache_dialog.inspect/select/confirm`，详见
[完整调用及收尾链条](reusable_operations.md#有限缓存选项流程)。这不是通用 Yes/No
回答器，也不处理正文未知的恢复提示。0.3.57 公共封装已在所属工程完成精确提示的
完整七控件读取、选择、独立选中读回、确认及原调用返回核对；原失败继续保留。
缓存矩阵完整性仍未验证，详见 VALIDATION。以下为早期原型的现场证据。

已在真实 CST 2026 Qt 弹窗中通过 UI Automation 读取并核对窗口归属、标题、完整选项
和按钮，程序化选择 `Store current results in result cache`，在下一次独立只读检查
确认该选项 `selected=True` 后再 Invoke 确定按钮。选择可能异步生效，不把选择请求
返回当作已选中。这个流程只适用于归属及语义已核对、且已有结果保留授权的现场。

原 SDK 调用阻塞期间没有追加 SDK 写入；原调用返回后，guard 仍保留
`blocked_by_dialog` 失败证据。继续前读取原任务返回、实际保存历史、几何和工程摘要，
核对现场及会话保存基线后恢复，不能把错误框消失当作整个阶段成功，也不盲目重放。
该现场证明了选项可程序化操作，没有证明缓存内容完整可读或 DeleteResults/quiet
模式能消除提示；不对所有 Qt 弹窗作同样保证。

依据为本机 CST Studio Suite 2026 官方帮助，路径相对于安装目录：

- `Online Help/Python/source/cst.interface.html`：`DesignEnvironment.set_quiet_mode`、`quiet_mode_enabled`。
- `Online Help/mergedProjects/VBA_3D/common_vbaapp/common_vbaappapplication_object.htm`：`DeleteResults`、`AskForDeleteResults`。
- `Online Help/mergedProjects/VBA_DES/special_vbacommands/projectobject.htm`：原理图 `DeleteResults`。
- `Online Help/mergedProjects/3D/common_general/common_general_result_question.htm`：各个删除/缓存/另存选项的含义。

上述原生 API 说明为文档核对结论；它们不因 UIA 操作链通过而获得缓存保留验收，
仓库也没有新增自动清理接口。实际操作以当前安装版本帮助为准，不提高求解验收等级。

## 服务与所属会话

`CstBackend` 默认开启巡检，可配置 `dialog_poll=1.0`、`dialog_timeout=None`。
执行线程保存 DE.pid，监测线程只读该整数。服务和所属会话在启动期间等待目标 PID，
取得 PID 后才枚举对应进程的窗口。等待期间仍计入已配置的步骤时限。
任务记录中的 `runtime_diagnostics` 字段：

| state | 含义 |
|---|---|
| `clear` | 目标进程未发现可见阻塞弹窗。启动期间若 `target_pid=null` 且 `scope_confirmed=false`，表示仍在等待目标 PID |
| `blocked_by_dialog` | 目标 PID 有阻塞弹窗，附标题、正文、按钮 |
| `dialog_detected` | 显式全局巡检发现弹窗，归属未确认 |
| `timeout` | 步骤超时，未发现可见阻塞弹窗，没有取消 SDK |
| `monitor_error` | 检测失败，附结构化错误，不能解释为没有弹窗 |

`attention_required=true` 时 `wait()` 提前返回诊断，Python 服务与所属会话共用。
此时生命周期 `status` 仍为 `running`，用于保持串行/取消语义；必须同时检查诊断，不能继续盲等。
独立监测的变化落盘到任务记录和事件流；确认阻塞的原调用返回后，以 `cst_dialog_blocked`
或 `cst_step_timeout` 失败，防止关闭错误框后假报成功。任务仅使用目标 PID 范围内的弹窗证据。

验收分开记录：离线回归、真实 Win32 测试消息框、真实 CST/Qt 弹窗以及 EM 求解是不同层次。
本功能没有改变 EM 求解的既有验收状态。
