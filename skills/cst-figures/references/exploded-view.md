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

## 初始化可复用项目

需要反复改层厚、交接可编辑模板或从零搭建绘图项目时，用 `--init pcb` 或
`--init package`（BGA）。已有全局 Z 坐标的最终轮廓直接按下节出图。
选择新的项目目录，初始化不会覆盖已有目录。仓库根目录示例用项目的 `plot` 依赖。

```powershell
$py = (Resolve-Path '.\.venv\Scripts\python.exe').Path
$run = '.\skills\keysight-ads-simulation\scripts\invoke_hidden.ps1'
$tool = '.\skills\cst-figures\scripts\exploded_view.py'
$project = '.\work\my-board'
& $run -Executable $py -ArgumentList @($tool, '--init', 'pcb', $project)
if ($LASTEXITCODE) { throw 'Initialization failed' }
# 用当前设计数据替换 stackup.json 中的示例，再按需重复这一步
& $run -Executable $py -ArgumentList @($tool, '--build', $project)
exit $LASTEXITCODE
```

编辑 `stackup.json` 的 `title`、`source`（来源和工况）、`unit` 与各层最终轮廓。
保留从下到上的顺序。项目层表用以下字段代替显式 `z`，全部使用同一长度单位。

| 字段 | 作用 |
|---|---|
| 顶层配置 `origin_z` | 第一层下方的基准高度，可为负 |
| 每层 `clearance` | 该层下方真实间隙，默认 0 |
| 每层 `thickness` | 实际厚度，薄片可填 0。改动后上层高度联动 |
| 顶层配置 `display_gap` | 额外显示距离，`null` 自动，0 为装配投影 |

`--build` 更新 `output/layers.json`（真实 Z 坐标）、`output/exploded.png` 和
`output/exploded.svg`，保留输入。绘图校验失败时旧图仍在，先检查退出码再使用。
交接整个项目目录，内含重绘脚本、后台启动器、局部样式和 README。移到其他机器后按
README 指定装有 NumPy 和 Matplotlib 的 Python。项目内脚本是初始化时的版本快照。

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
