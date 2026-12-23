# 复用 Blender 场景

用于已保存的静态分件装配。优先取用户指定的 .blend，或匹配版本与材料的已核验场景。输入为装配、爆炸还是局部视图先看原项目记录。直接用 Blender 自带的 bpy 读取，省去重新解析历史、构造网格、连接 CST 和重复导出。

## 低输出运行

使用仓库或安装版的 skills 目录。输入、方案均取绝对路径，输出目录须新建。仅加载可信的 .blend 和材质库。关闭自动执行脚本，使用独立 Blender 进程。首次只需确认场景身份、单位、对象名和当前可见性时，省略 --plan 和它的路径，会只写清单与摘要。已有可靠清单则直接用方案。

~~~powershell
$skills = (Resolve-Path .\skills).Path
$py = (Resolve-Path .\.venv\Scripts\python.exe).Path
$blender = $env:BLENDER_EXE
if (-not $blender) { $blender = (Get-Command blender.exe -CommandType Application -ErrorAction Stop).Source }
$source = (Resolve-Path .\work\assembly.blend).Path
$plan = (Resolve-Path .\work\view.json).Path
$out = "$PWD\work\view01"
& "$skills\keysight-ads-simulation\scripts\invoke_hidden.ps1" -Executable $py -ArgumentList @(
  '-B', "$skills\cst-blender\scripts\views.py", '--blender', $blender,
  '--input', $source, '--plan', $plan, '--output', $out)
exit $LASTEXITCODE
~~~

脚本仅回传计数和 report.json 路径。按目标名称从 inventory.json 提取 bounds_mm（X、Y、Z 各两端）、slots、hidden 和位置矩阵。优先用上一轮的 report.json、相机或图版脚本。日志留在 blender.log，失败时只看末尾异常和对应行。每次使用新输出目录。已有源文件保留。成功时核对 report.json 的 reopened、moved_mm、materials、hidden、images 和 after.json，按需检查低分辨率缩略图，别将全清单、渲染日志或原始网格带入对话。

## 分组爆炸

以下都是可直接保存的 JSON 方案，替换成当前项目的对象名和实测尺寸。match 是大小写敏感的名称列表，优先用 cst_name，否则用 Blender 对象名。支持星号等 shell 通配符。每个模式都须命中，同一操作中每个对象或材质槽只改一次。位移 mm 是沿世界 XYZ 的增量。只移动无父级、约束及动画的独立静态网格。先确认固定基准，按同一位移移动芯片、金属、二极管和键合线，外壳、介质和焊针随其接口整体移动。确认移动后的联合包围盒，留出标注和紧固件投影空间。

~~~json
{
  "moves": [
    {"match":["Housing:Upper"], "mm":[0,0,24]},
    {"match":["Chip:*","Wire:*"], "mm":[0,0,12]},
    {"match":["Connector:*"], "mm":[0,-8,12]}
  ],
  "studio":true, "samples":4,
  "views":[{"id":"assembly","center_mm":[0,0,12],"width_mm":60,"px":[600,800],"angles_deg":[30,26]}]
}
~~~

studio 仅在新视图中启用简易棚灯，隐藏原灯并替换世界背景。已有满意的灯光时省略。用已有爆炸场景再出图时省略 moves。已记录非零 explode_mm 的物体需要重新分组时，先用 {"restore":true,"render":false} 另存复位场景。该字段按本工具的世界坐标毫米约定解释，外部场景须核对来源。

## 装配复位与局部放大

从原装配开始则去掉 restore。hide 仅隐藏明确指定的遮挡件。下例从带位移记录的爆炸图复位，在一个进程里渲染两处，生成独立正交相机。对成对金丝使用两根线的联合外框，核对两个落点和弧顶。二极管取管体、焊盘和胶区的联合外框。在实际分件包围盒中点布置中心，按斜视投影加边距，优先调整相机、视场和遮挡件，保持物理尺寸。

~~~json
{
  "restore":true, "hide":["Housing:Upper","Hardware:*"], "samples":8,
  "views":[
    {"id":"chip","center_mm":[0,0,0],"width_mm":12,"px":[1200,600],"angles_deg":[4,62]},
    {"id":"bond","center_mm":[0,0,0.04],"width_mm":0.3,"px":[600,384],"angles_deg":[15,39]}
  ]
}
~~~

center_mm 用操作后的全局中心，width_mm 为画面水平宽度，px 按宽、高排列，angles_deg 是从 −Y 朝 +X 的方位角、从水平面向 +Z 的仰角。1 个像素对应 width_mm / 水平像素数 mm。用各视图自己的比例尺。每个相机记录 view_px，重开后切换相机时同步分辨率。场景默认打开第一幅；每个 PNG 使用独立分辨率。只需要另存场景时设置 render 为 false。材质和灯光等外观不代表物性。画面标注复用原图版脚本，避免重绘已有引线。

## 仅换材质

只提供 materials 即保留原相机、灯光、采样、视角与装配关系，以当前相机输出 current.png。多槽对象按 slot 从 0 指定；共享网格使用对象级覆盖。库文件相对方案 JSON 解析，按名称追加材质。核对真实显示名称，避免误改同材质的螺钉、连接器和金丝。

~~~json
{"materials":[{"match":["Housing:Upper","Housing:Lower"],"library":"reference.blend","name":"Gold housing","slot":0}]}
~~~

无参考库时可按线性 RGB 指定 Principled BSDF。示例为金色外观。

~~~json
{"materials":[{"match":["Housing:Upper","Housing:Lower"],"name":"Gold housing","rgb":[0.858,0.521,0.091],"metallic":0.78,"roughness":0.355}]}
~~~

保存 scene.blend 后重开，逐一对照网格名称、顶点和面数量、渲染可见性、变换、全局包围盒与材质槽。查材料变更列表只含目标。对预览确认遮挡、颜色、目标边界和标注，再用正式像素尺寸出图。对同一输入使用不同方案时每次从对应基准场景读取。

## 透明反光石英

石英基片与两端石英探针按介质玻璃着色。先在清单里核实名称，单独选择介质；背金、顶层金属、PCB、胶区和金丝分别保留。以下参数用于外观示例，按场景调整透射、折射率、微表面粗糙度和浅色调。保留材质原始 cst_material 属性。已有参考库时优先使用上一节的 library。

~~~json
{"materials":[{"match":["Substrates:Quartz","Probe*:Quartz"],"name":"Quartz glass","rgb":[0.32,0.54,0.945],"metallic":0,"roughness":0.035,"transmission":0.94,"ior":1.46,"transparent_shadow":true}]}
~~~

透射权重 transmission 与反光由 Principled BSDF 计算。薄片下的金属在 Cycles 中发黑时，transparent_shadow 仅将阴影射线切到透明着色器，近似透光阴影，默认关闭。预览时核查基片边缘、反射高光、背面金属、两侧焊盘及金丝落点。在不改变几何的前提下调整照明与着色。
