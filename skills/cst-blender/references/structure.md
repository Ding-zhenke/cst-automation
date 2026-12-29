# 参数化三维结构示意图

从建模源码、设计量或已核对尺寸生成下列 JSON，统一用全局毫米坐标。优先取已有同版场景。已有外部 .blend 用[场景方案](views.md)，复杂开槽、侧孔或精确异形轮廓优先复用真实网格。仅需二维层表时用[分层出图](../../cst-figures/references/exploded-view.md)。

## 一次输入，多视图

以下为演示尺寸。实际出图保留生成 JSON 的参数源，注明省略、示意或放大的部分。

```json
{
  "parts": [
    {"name":"Board","material":"pcb","box":[-6,-4,0,12,8,0.72]},
    {"name":"Pad","material":"copper","box":[-3.5,-2.3,0.72,5,4.6,0.14]},
    {"name":"Chip","material":"silicon","box":[-3,-1.8,0.86,4,3.6,0.7]},
    {"name":"Trace","material":"gold","box":[2.4,-0.6,0.72,3.6,1.2,0.11]},
    {"name":"Via","material":"gold","path":[[4.8,2.8,0.72],[4.8,2.8,1.4]],"radius":0.38},
    {"name":"Bond","material":"gold","radius":0.085,
     "path":[[0.5,0,1.56],[0.7,0,2.1],[1.2,0,2.48],[1.8,0,2.51],[2.5,0,2.05],[3.2,0,0.83]]}
  ],
  "views":[
    {"id":"assembly","angles_deg":[26,32],"px":[1200,800],"labels":[
      {"text":"硅芯片","at_mm":[-2,0,1.56],"xy":[0.16,0.18]},
      {"text":"键合线","at_mm":[1.8,0,2.51],"xy":[0.78,0.14]}]},
    {"id":"top","preset":"top","px":[900,640]}
  ]
}
```

- box 为最小角 x、y、z 和沿正轴的长、宽、高。path 加 radius 定义圆截面，两个点为任意朝向圆柱，多点为沿中心线扫出的线材。弧线先沿真实路径采样，检查弯折处和两端。零件名唯一。外观可选 gold、copper、aluminum、silicon、quartz、pcb、dielectric。
- 正交视图默认等轴测并自动留边，preset 可选 iso、top、front、side，或用 angles_deg 指定方位、仰角。局部放大在视图内加 `"center_mm":[2,0,1.5],"width_mm":5`。labels 用展示后的世界坐标 at_mm 和自左上角起的相对位置 xy。默认微软雅黑，其他字体用顶层 font 指向支持文字的字体文件。
- 爆炸图在顶层加 `"moves":[{"match":["Chip","Bond"],"mm":[0,0,3]}]`，按实际装配关系分组，移动后同步更新标注点。隐藏件用 `"hide":["Via"]`。剖切可用 `"section":{"axis":"x","mm":0,"keep":"low"}` 配合 side；先切再移动。low 保留坐标较小一侧，high 保留较大一侧。切面穿过弯线时先拆成直段。剖切生成封口，源几何保留。

## 后台运行

宿主 Python 需要 NumPy、Pillow，仓库 plot 环境已包含。下例在仓库根执行，安装版替换技能根和解释器。使用独立新输出目录。

```powershell
$skills = (Resolve-Path .\skills).Path
$py = (Resolve-Path .\.venv\Scripts\python.exe).Path
$tool = "$skills\cst-blender\scripts\structure.py"
$run = "$skills\keysight-ads-simulation\scripts\invoke_hidden.ps1"
$inputFile = (Resolve-Path .\structure.json).Path
& $run -Executable $py -ArgumentList @('-B',$tool,'--input',$inputFile,'--preview','--output',"$PWD\draft")
exit $LASTEXITCODE
```

默认自动选用 Blender，缺失时由 Python 按同一正交投影与深度缓存生成不透明示意图。强制选择用 `--backend python` 或 `--backend blender`。指定程序用 `--blender`。路径错误或渲染失败直接报错，查 blender.log 尾部。

预览最长边 720 px，最多 4 次采样。核对目标缩略图的遮挡、投影、位置、文字和裁切。正式图去掉 `--preview` 并换输出目录。Blender 预览通过后加 `--reuse "$PWD\draft"` 复用可信的 base.blend，允许改变视图、标签、顶层 samples、隐藏和爆炸位移。几何、预设材质、剖切、生成代码或基准文件变化时重新生成。scene.blend 保留本次相机和展示状态，文字由 Python 叠加到 PNG。

常规只读一行摘要和目标缩略图。input.json、plan.json、report.json 和 Blender 清单留在输出目录，按需提取目标字段。
