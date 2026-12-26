# 三维装配演示 GIF

复用可信的静态分件 .blend。先按[场景复用](views.md)查清单、可见性、分组和单位。优先使用现有爆炸场景的世界坐标毫米位移 `explode_mm`。若从合盖装配开始，按同一篇文档的 `moves` 指定每组总位移。两种来源选一种。镜头只改变零件位置、可见性和正交相机，原文件保留。

## 分镜

示例演示一个上下壳体和芯片。将对象名、位移、相机及标注点换成所选版本的实际数据。已有位移记录时删去 `moves`。无灯光的源场景可启用 `studio`。保留已有棚灯时省略该项。材质覆盖沿用静态视图的 `materials`。

```json
{
  "project":"射频模块", "px":[1024,600], "fps":15, "samples":4, "studio":true,
  "moves":[
    {"match":["Housing:Upper"],"mm":[0,0,32]},
    {"match":["Chip:*","Wire:*"],"mm":[0,0,15]}
  ],
  "loop_fade":0.5,
  "shots":[
    {"title":"整机外观","caption":"上盖与底座合拢。","explode":0,
     "center_mm":[0,0,0],"width_mm":60,"angles_deg":[32,28],"hold":1.8},
    {"title":"装配分解","caption":"沿装配轴分离上盖和芯片。","explode":1,
     "center_mm":[0,0,16],"width_mm":90,"angles_deg":[24,22],"travel":2.4,"hold":2.5,
     "labels":[{"text":"上盖","at_mm":[8,0,34],"xy":[0.84,0.19]},
               {"text":"芯片","at_mm":[0,0,15],"xy":[0.82,0.5]}]},
    {"title":"腔内组件","caption":"移开上盖，观察芯片位置。","explode":0,
     "center_mm":[0,0,0],"width_mm":36,"angles_deg":[10,56],"hide":["Housing:Upper"],"fade":0.4},
    {"title":"芯片键合","caption":"两根金丝横跨焊盘间隙。","explode":0,
     "center_mm":[0,0,0.04],"width_mm":0.3,"angles_deg":[15,39],"hide":["Housing:Upper"],
     "travel":2.4,"hold":2.5}
  ]
}
```

- `px` 是 GIF 的总宽高，横向比例 1.25 到 2.1。右侧三维画面占总宽的 69%，`width_mm` 对应这部分的水平视宽。相机中心和引线落点都取该镜头当前位移下的全局毫米坐标。比例尺随视宽计算，分解间距仅用于展示。
- `explode` 为装配到分解的位移比例，首镜为 0，至少一次通过 `travel` 运动到 1。零件始终从同一基准定位，芯片及其金属、金丝保持成组。先核对装配时上盖可见。每镜的 `hide` 仅在源场景原有隐藏项上追加，换镜时重新指定。
- `hold` 为停留秒数，默认 2 秒。`travel` 为进入本镜的连续运动秒数，使用同一隐藏清单。切换遮挡件或跨区域特写时用 `fade` 淡化，省略两者则直接切换。`loop_fade` 设置末镜到首镜的淡化秒数。默认 15 fps，GIF 按 10 ms 计时。停留使用单帧延时。
- 每条 `labels` 的 `xy` 是标注中心在三维画面内的相对位置，从左上角 (0,0) 到右下角 (1,1)。停留时显示标注。`caption` 内用 `\n` 分行，最多四行。默认微软雅黑，用 `font` 和 `bold_font` 指定支持所用字符的字体文件，可相对方案定位。

## 导出和核对

使用 Blender 5.2 和带 Pillow 9.2 以上的宿主 Python（项目 `screenshot` 可选依赖）。[动画脚本](../scripts/animate.py)调用[静态脚本](../scripts/views.py)重开核验，再渲染真实三维帧，由[标注脚本](../scripts/gif_labels.py)生成文字与引线。可先加顶层 `"preview":true` 只渲染各停留镜头，检查分镜。正式输出时去掉该项，选择新的输出目录。

```powershell
$skills = (Resolve-Path .\skills).Path
$py = (Resolve-Path .\.venv\Scripts\python.exe).Path
$blender = $env:BLENDER_EXE
if (-not $blender) { $blender = (Get-Command blender.exe -CommandType Application -ErrorAction Stop).Source }
& "$skills\keysight-ads-simulation\scripts\invoke_hidden.ps1" -Executable $py -ArgumentList @(
  '-B', "$skills\cst-blender\scripts\animate.py", '--blender', $blender,
  '--input', (Resolve-Path .\work\assembly.blend).Path,
  '--plan', (Resolve-Path .\work\show.json).Path, '--output', "$PWD\work\show01")
exit $LASTEXITCODE
```

核查 `storyboard.png` 的标注、视角、落点和文字，再看 `assembly.gif` 的展开路径、放大过程及循环衔接。`scene.blend` 保留已核验的静态分解姿态，`timeline.json` 记录实际三维帧的镜头和位移比例，`frames/` 保存无文字渲染。`report.json` 记录重开结果、位移、各镜隐藏项及正式 GIF 逐帧解码得到的时长和帧数。淡化中间帧在编码时生成。输出的 `plan.json` 记录此次渲染使用的方案。保留输入来源和原始方案目录，以便复用相对路径的字体与材质库。
