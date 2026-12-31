---
name: cst-figures
description: 结构示意图、三维结构图、几何预览、PCB 或封装分层爆炸图。Use for 3D structure schematics with optional local Blender rendering, stackups, field maps, spectra or electromagnetic figures.
---

读完本入口和当前操作要求的引用章节，按[完整阅读规则](../README.md#完整阅读规则)补读和恢复。

# 科研图与结构预览

- 需要常见天线参考图时，先用 [Antenna Magus 检索与尺缩](../../docs/guides/antenna-magus.md) 取原图，注明参考频率、已锁定尺寸和预测值。新设计审阅图按实际候选参数绘制。
数据及尺寸由当前工程、用户输入或已保存结果取得；绘图本身不授权修改模型或运行求解。通用结构图和科研数据图使用 Python/Matplotlib 等精确工具，不能用生图猜测数据或真实尺寸。

- 画三维结构示意图时走 [Blender 场景复用](../cst-blender/SKILL.md)。优先复用已有 .blend 或用真实参数直接出图，自动探测本机 Blender。参数图缺少 Blender 时用 Python。二维尺寸、平面版图和层表图继续用 Matplotlib。仅需示意时优先离线出图。
- PCB 或封装爆炸图先读[分层出图](references/exploded-view.md)。需要可编辑模板或反复改层厚时用[项目脚手架](references/exploded-view.md#初始化可复用项目)。复用建模轮廓，只在图中拉开各层。需要实际合并实体时转[建模](../cst-modeling/SKILL.md)。
- 先核对输入列、坐标、单位、复数约定及无效样本；保持采样事实，不擅自平滑、插值、补零或删除异常点。
- 结构图与建模共用参数和坐标，等比例画真实轮廓、层叠、端口、极性及关键尺寸；未知量标待确认，夸张显示注明非按比例。专门晶格/相区语义使用目标领域规范。
- 用户要求全参数或独立优化变量时，使用建模的实体段→参数覆盖表检查标注完整性；
  主图放不下就补局部图。固定量、派生量、独立变量和同初值的独立实例要可区分，
  不以“主要参数已标”替代用户要求的全部范围。
- 数据图按物理问题组织，器件指标由 [cst-device-characterization](../cst-device-characterization/SKILL.md)确定，读取身份由 [cst-results](../cst-results/SKILL.md)保留。
- 字体、字号、配色及导出先读[统一样式](references/style.md)。[样式资产](assets/research.mplstyle)提供可覆盖默认值；用局部 style context，不永久更改全局样式。
- 保存可复现源码与输入来源。按用户或专项报告要求选择格式；普通快速预览默认 PNG。打开导出图检查遮挡、裁切、缺字、图例、色条与最终字号。画出图不等于物理结论通过。

普通绘图直接生成；用户明确需要交互精修且环境可用时再接已有绘图工具，相关第三方插件不随本插件打包或自动安装。
