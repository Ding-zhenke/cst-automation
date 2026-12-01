# 只读 CST 窗口截图

只需看当前窗口外观、原理图布局、已显示结果或弹窗时，直接截取目标窗口并查看 PNG。
先用 API、日志或已有文件回答能直接读取的问题；不要为同一信息重复截图。
需要打开未显示的对话框、切换页面或操作控件且 API 无法完成时，才进入 Computer Use。

`cst_solver.window_capture` 是独立的 Windows 桌面读取入口。它不加载 CST SDK、
不附加工程、不调用 UI Automation、不前置/恢复/点击窗口，也不切换 quiet mode。
因此不需要启动或升级 worker，也不会向正在执行的 CST 调用追加 SDK 操作。
它没有 MCP 或 session `inspect` 路由；不要把 `captures` 填入 `inspect`。

截图使用可选依赖 `Pillow>=9.2`，在相应虚拟环境安装 `cst-automation[screenshot]`；
源码开发环境可安装 `.[screenshot]`。普通模块导入和窗口清单不需要 Pillow。
截图必须在能读取目标 Windows 桌面的执行环境中进行，缺少桌面访问时报告原始原因。

## 选择已经核实的窗口

从所属会话或原任务记录取得 CST PID 和进程创建时间，并核对当前进程身份。
创建时间使用 `cst_solver.host.process_identity(pid)` 返回的 Windows FILETIME
十进制字符串；不能混用 Unix 秒、进程号或历史 PID 作为身份。
会话 `environment.started` 若保存的是同一 FILETIME 整数，可用 `str(...)` 转为字符串；
历史 `psutil.create_time()` 的秒数不能直接代入。
该函数只提供 OS 进程身份，不证明进程属于当前工程；工程归属仍由所属记录确定。

先列出该进程的窗口，从标题和 HWND 选择实际要看的主窗口或弹窗，不猜句柄：

```python
from cst_solver.window_capture import list_windows, capture_window

windows = list_windows(
    pid=owned_pid, expected_creation_time=owned_creation_time,
)
# observed_hwnd 来自本次枚举，output_png 是工作目录内的新绝对 .png 路径。
receipt = capture_window(
    output_png,
    pid=owned_pid, expected_creation_time=owned_creation_time,
    hwnd=observed_hwnd,
)
```

Windows 非交互调用仍使用[隐藏启动器](../../skills/keysight-ads-simulation/scripts/invoke_hidden.ps1)。
以下变量须由调用方填入实际已核实的身份、句柄和工作目录路径：

```powershell
$hidden = (Resolve-Path 'skills/keysight-ads-simulation/scripts/invoke_hidden.ps1').Path
$py = (Resolve-Path '.venv/Scripts/python.exe').Path
& $hidden -Executable $py -ArgumentList @(
    '-m','cst_solver.window_capture','list',
    '--pid',$cstPid,'--expected-creation-time',$cstCreationTime
)
& $hidden -Executable $py -ArgumentList @(
    '-m','cst_solver.window_capture','capture',
    '--pid',$cstPid,'--expected-creation-time',$cstCreationTime,
    '--hwnd',$cstHwnd,'--output',$outputPng
)
```

输出为 PNG 路径与小型 JSON 回执。使用本地图像查看工具（例如 `view_image`）
读取返回路径，不启动 Computer Use，也不把图片 base64 或完整控件树打印到对话。
保留回执与 PNG，记录这次图像对应的进程、窗口和时间。

## 控制图像范围与重复读取

默认 `max_size=1600` 限制最长边，适合先做一次整体外观检查。
需要细看文字或局部连线时，可用 `crop=(left, top, right, bottom)` 指定窗口内像素区域，
CLI 对应 `--crop left top right bottom`；这些是截图像素坐标，不是 CST 模型坐标。
优先查看必要区域，只在实际画面变化或原图不足以回答问题时追加截图。
需要保留更高分辨率时显式调整 `max_size`，CLI 对应 `--max-size`；`0` 保留原始像素。
裁剪按完整窗口的物理像素矩形计算，包含系统 resize border，右/下边界不包含在内。
PNG 和同名 `.json` 回执都必须使用新路径，不覆盖已有证据。
图像本身仍占用视觉输入额度；减少无关区域、控件树和多轮交互有助于控制开销，
不能承诺固定的 token 降幅。

截图来源是目标窗口所在屏幕区域，不是后台窗口独立渲染。
其他窗口遮挡时，图像可能包含遮挡内容；裁剪不会自动消除遮挡。
窗口隐藏、最小化、DWM 隐藏（例如位于其他虚拟桌面）、身份变化或桌面不可读取时报告失败，不自动恢复、置顶、
重连或反复重试。按实际需要处理显示条件，不能把黑图、空图或截图失败当作正常界面。
超出虚拟桌面包围矩形的部分会裁切并记录 `clipped`，完全处于其外则失败。
该矩形可能包含多显示器之间的空隙；回执明确不验证屏幕间空隙覆盖，仍需查看实际图像。

截图只说明当时可见画面。精确参数、网表、曲线和收敛仍优先使用结构化读回；
截图不证明原 SDK 调用已返回、整个 DS 空闲、工程已保存或求解成功。
弹窗操作继续遵循[完整正文、按钮和进程归属检查](cst_dialogs.md)，
不能用看图补造程序化操作所需的控件身份。

要交付纯三维结构图时，可继续使用[结果技能](../../skills/cst-results/SKILL.md)
的 `capture_model_view_png`。该原生导出会选择 model view，需要所属 worker；
与保持当前画面的 OS 窗口截图分别使用。
