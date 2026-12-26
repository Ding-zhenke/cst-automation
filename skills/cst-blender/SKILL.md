---
name: cst-blender
description: 从已保存的 CST MWS 工程导出实际三维实体到 Blender 或 .blend，按零件保留组件、材料、全局位置和尺度，后台保存并重开核验。复用 .blend 绘制三维爆炸图、装配分解 GIF 动画、部件讲解、芯片特写、局部放大、还原装配或仅修改指定材质。CST solid export, Blender assembly, exploded-view GIF, detail camera and material edits.
---

# CST 到 Blender 与场景复用

## 已有 .blend

需要动图时读[爆炸动画与芯片特写](references/animation.md)。用[动画脚本](scripts/animate.py)从整机展开到部件标注，最后推进到芯片细节，检查分镜及循环 GIF。

直接读[爆炸、局部视图和换材质](references/views.md)，使用[离线脚本](scripts/views.py)。从基准场景另存，按原生名称选件，重开核对。无须 CST 会话或重新导出。只读目标清单和运行摘要，完整记录留在输出目录。已有分层表的二维图走 [cst-figures](../cst-figures/SKILL.md)。

## 从 CST 新导出

先读[所属会话](../cst-sessions/SKILL.md)，按[首次绑定](../cst-sessions/references/session-operations.md#首次绑定)在项目仓库根取得本对话的 `$conversationRef`。核对已保存源工程和同名目录、可用空间、空闲会话及权限。使用有许可证的宿主、已安装 cst-automation 0.4.8 或兼容版的 Python、Blender 5.2。原生阶段走后台启动器。脚本仅接受本任务无活动工程的会话，新项目 ID 用简短 ASCII，输出用独立新路径。已有在途操作按原请求跟踪。

仓库中 `$skills` 指向根目录 skills，安装版指向插件 skills。替换下列输入路径。使用[执行脚本](scripts/convert.py)调用[Blender 脚本](scripts/blend.py)。

```powershell
$skills = (Resolve-Path .\skills).Path
$py = (Resolve-Path .\.venv\Scripts\python.exe).Path
$source = (Resolve-Path .\example.cst).Path
$blender = $env:BLENDER_EXE
if (-not $blender) { $blender = (Get-Command blender.exe -CommandType Application -ErrorAction Stop).Source }
$out = "$PWD\work\assembly.blend"
& "$skills\keysight-ads-simulation\scripts\invoke_hidden.ps1" -Executable $py -ArgumentList @(
  "$skills\cst-blender\scripts\convert.py", '--source', $source, '--reference', $conversationRef,
  '--project-id', 'assembly01', '--blender', $blender, '--output', $out)
exit $LASTEXITCODE
```

1. `import_project` 复制归档和同名目录。所属 worker 的 `solid-stl-v1` 提供 [export_solid_stl](../../docs/PUBLIC_API.md#export-from-an-open-3d-project)。按原生实体序号选择树节点，STL.WriteCAD 输出全局毫米三角网格和 manifest.json。端口、激励、历史和场结果留在 CST。
2. 后台启动两个 Blender 进程，分别保存和重开。每个组件对应集合，每个实体对应网格，顶点保留全局 XYZ，1 BU = 1 mm。材料按原名建槽，外观着色由后续绘图任务定义。超长名称以自定义属性 cst_name、cst_component、cst_material 为准。
3. 核对同名 .check.json 的实体数、三角面数、材料、包围盒、STL 到 Blender 的 max_error_mm 及 CST 宽松包围盒差值 cad_box_delta_mm。曲面有离散误差，检查相对最小结构尺寸。核对 .receipt.json 内源文件摘要、job、清单、退出回执，再按[过程工程清理](../cst-project-lifecycle/SKILL.md)核对退休登记并清理副本。
4. 遇到错误保留日志和原任务，按[诊断](../cst-diagnostics/SKILL.md)核实会话与弹窗。若已有可靠清单，用 `--manifest 绝对路径` 替换 source、reference、project-id 三组参数，在新输出位置单独重做 Blender 步骤。此模式只读交换文件，原会话收尾需独立核对。
