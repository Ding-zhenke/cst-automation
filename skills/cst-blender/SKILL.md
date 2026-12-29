---
name: cst-blender
description: 根据尺寸或建模参数画三维结构示意图，自动探测 Blender，后台渲染、剖切、标注和复用场景。从 CST MWS 导出实体到 .blend，保留组件、材料、全局位置和尺度。复用 .blend 绘制爆炸图、装配 GIF、芯片特写或修改材质。3D structure schematic, Blender render, CST solid export, exploded-view GIF.
---

# 三维结构图

同版重绘先查项目 `viewsets/<图组>/views.lock.json`，仓库内项目默认放在 `work/viewsets/`。已核对版本且构图、标注均沿用时，按下式一次后台重绘。只读一行回执，核对交付图缩略图。输入变化时查对应文件，保留旧版。

```powershell
# $s 为插件或仓库 skills 目录，$py 为项目 Python。输出用新目录。
& "$s\keysight-ads-simulation\scripts\invoke_hidden.ps1" -Executable $py -ArgumentList @(
  '-B',"$s\cst-blender\scripts\viewset.py",$folder,'--output',$out,'--compose')
exit $LASTEXITCODE
```

`--compose` 仅用于已审阅可信的本地图版脚本，纯渲染省略。每次从原场景渲染并重开核验。失败先查提示指向的日志尾部。

其他任务只读命中的一项。

- 新建图组或改版用[图组索引](references/viewset.md)。
- 已有 .blend 改视角、爆炸、复位或材质用[静态视图](references/views.md)，GIF 用[动画](references/animation.md)。
- 仅有几何参数用[参数图](references/structure.md)，自动探测 Blender，缺失时回退 Python。二维层表走[绘图](../cst-figures/SKILL.md)。
- 从 CST 新导出，按[实体导出](references/export.md)执行。
