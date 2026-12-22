# PCB 与封装爆炸图

从同一工况的建模参数、已导出的实际轮廓或用户层表生成 JSON。记录来源、坐标系和单位。
缺少外形时先说明缺项。只有板框和层厚时可画层叠示意，明确标出省略的布线或器件。
示例仅供演示。脚本不解析 `.cst`、Gerber 或 STEP，不启动 CST。

## 输入与图意

共用全局 XY 和单一长度单位，沿 +Z 从下到上排列。每个展示层统一材质和 Z 范围，
同层多个图形放入 `parts` 一起移动。上下层铜即便同材质也分两层。
以下示例的铜箔厚 0.035 mm，介质孔与顶层环形焊盘同心。

```json
{"title":"PCB section","unit":"mm","layers":[
  {"name":"Core","material":"FR-4","color":"#489d91","z":[0,1.2],
   "parts":[{"rect":[0,0,12,8],"holes":[{"circle":[4,3,0.3]}]}]},
  {"name":"Pad","material":"Copper","color":"#d98a46","z":[1.2,1.235],
   "parts":[{"circle":[4,3,0.8],"holes":[{"circle":[4,3,0.3]}]}]}
]}
```

| 字段 | 含义 |
|---|---|
| `z` | 实际下、上表面坐标，允许零厚度薄片。各层区间不可交叠 |
| `rect`、`circle` | 左下角 x、y、宽、高，或圆心 x、y、半径 |
| `polygon` | 按边界顺序排列的简单多边形顶点 `[[x,y],…]`，自动闭合 |
| `holes` | 在单个轮廓内列出互不相交的贯穿孔或窗口，沿用上述平面图形 |
| `ball` | 焊球中心 `[x,y]`，直径为该层厚度。每个实际球位单独列出，保留缺球位置 |

使用最终轮廓，避免把重叠构造块直接叠画。跨层过孔保留各层实际孔位和焊盘，
另用剖面说明孔壁连接。重叠高度的包封体、键合线等复杂三维结构需要专门投影或剖面。
不要把显示间距当空气层写回工程。建模时另按[同层实体合并](../../cst-modeling/references/geometry-review.md#同层实体合并)处理。

## 运行与检查

使用 NumPy 和 Matplotlib（项目 `plot` 可选依赖）。以下从仓库根目录运行，
安装版按实际技能目录解析[脚本](../scripts/exploded_view.py)与[后台启动器](../../keysight-ads-simulation/scripts/invoke_hidden.ps1)。

```powershell
$run = '.\skills\keysight-ads-simulation\scripts\invoke_hidden.ps1'
$py = '.\.venv\Scripts\python.exe'
$tool = '.\skills\cst-figures\scripts\exploded_view.py'
& $run -Executable $py -ArgumentList @($tool, '--example', 'pcb', 'board.json')
if ($LASTEXITCODE) { throw 'Example failed' }
& $run -Executable $py -ArgumentList @($tool, 'board.json', 'board.png')
if ($LASTEXITCODE) { throw 'PNG failed' }
& $run -Executable $py -ArgumentList @($tool, 'board.json', 'board.svg', '--gap', '12')
exit $LASTEXITCODE
```

`--example package` 生成 BGA 演示输入。已有自己的 JSON 时跳过示例生成，直接指定输入和输出。
默认自动选择间距，`--gap` 是每对相邻层之间额外增加的显示距离，单位同输入。
设为 0 可检查装配投影。图中厚度始终由原始上下表面相减得到。

按[样式](style.md)打开成图，逐层核对方向、轮廓、孔位、焊球数、厚度、指引线和遮挡。
保存输入、命令和输出。爆炸图用于说明层序，真实接触和间隙仍看等比例剖面与工程读回。
