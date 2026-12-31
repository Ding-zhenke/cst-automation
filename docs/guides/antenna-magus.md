# Antenna Magus 结构检索与尺缩

先按拓扑、馈电方式和辐射方向选结构，再看频带与材料。用户已有尺寸、层叠或版图时保留这些约束。默认同时查找本机 CST 安装目录下的 Professional 结构图和示例库。检索与导出全程离线，不启动 CST 或 Magus。

## 专业版结构图

```text
cst magus --professional --output-dir work/professional
cst magus "微带 线性渐变槽" --band-ghz 76 116 --output-dir work/ltsa
cst magus Vivaldi --professional
cst magus --examples
```

第一条命令生成当前安装的结构图册。打开 `index.html` 可筛选关键词，点击单张图查看矢量细节。Python 使用 `lookup_magus('LTSA', library='professional')`。默认 `auto` 搜索可用来源，`examples` 限定示例库。指定示例 ID、数据库或独立参考时只查询该来源。可通过 `CST_INSTALL_PATH` 选择 CST 安装根目录。

- Professional 从 `AntennaMagus/datastore-professional.dat` 的结构目录索引，按同名路径合并可选的 `delta-professional.dat`。每项保留目录标识 `catalog_key` 和各视图的来源。按目录名和补充别名筛选，端射是按天线类型推断的选型提示。关键词可用 LTSA、Vivaldi、八木、线性渐变槽、微带等。
- `match=catalog` 只提供原图中的结构和尺寸符号。读取器只转换可直接读取的 `DesignSketches` 静态矢量图元，不执行 XAML。遇到受保护图纸或不支持的图元时记录提示。原生综合、参数和模型导出由已许可的 Magus 完成。取得参考尺寸和频率后可按下文整理为本地 JSON，再做尺缩。图中像素和符号不提供绝对长度。
- 示例和专业版可能包含同一拓扑。`catalog_count` 和 `reference_count` 分别统计专业版目录和参数记录，`count` 为匹配行数。按频带取参与估算只对提供数值的参考记录生效。专业版行单独列在后面，目标频带只作需求记录。

## 查找与取图

```text
cst magus
cst magus 端射 --band-ghz 76 116 --output-dir work/endfire
cst magus "rectangular patch" --frequency-ghz 2.45
cst magus --id 246 --band-ghz 76 116 --fixed-mm substrate_height 0.05 --output-dir work/patch
cst magus --reference my-design.json --frequency-ghz 10 --output-dir work/my-design
```

首行列出各来源的检索结果。按标题与标签检索，每个词都需命中，支持常见中文别名。例中的 ID 只作示范，按实际检索结果选择。用 `--database PATH` 指定数据库文件。多个参数候选依次按已知频段包含、参考点一致、接近目标的尺缩值排序。多条结果在终端只展示摘要。导出目录须为新目录，包含以下文件。

- `index.html` 并排展示原始结构图，逐项对照参数符号、原值、候选值与来源。
- `parameters.json` 保留当前库的条目 ID、标题、标签、参考频率、倍率、原图名称、参数和提示。
- `*-view-*.png` 来自该结构的图纸附件。用原文件名匹配参考表中的视图，输出时重命名。保留图中原标记，缩放后的数值见表格。
- `pro-*.svg` 是专业版设计图的本地静态预览，文件序号随版本变化，引用时保留目录标识与视图名。

Codex 在 Windows 上按[后台启动要求](../../skills/README.md#执行环境)调用仓库 Python，示例如下。

```powershell
& .\skills\keysight-ads-simulation\scripts\invoke_hidden.ps1 -Executable .\.venv\Scripts\python.exe -ArgumentList @('-m','cst_automation','magus','端射','--band-ghz','76','116','--output-dir','work/endfire')
```

## 选用参数

1. `direct_band` 表示原参数给出的频率上下限包含请求范围，沿用尺寸。`direct_anchor` 表示对应频点重合。只有中心频率时，完整带宽仍需验证。标签只用于搜索。
2. `scaled` 按 **参考频率 / 目标频率** 乘各长度。双边频段取算术中点，只有最低频率时对齐目标下限。单频输入指对应的参考频率，双中心频率时对齐频率比最接近的中心。参考频率值按长度倍率的倒数变化。若相对带宽不足，报告中会注明。
3. `--fixed-mm NAME MM` 可重复，适用于单个 ID 或本地参考。按用户要求锁定板厚、线宽等指定长度。例中的 0.05 mm 即 50 μm。角度、阻抗、介电常数、损耗角正切、阵元数等保留原值。逐项检查材料与加工条件，特别是换介质、铜厚、最小缝隙与馈线阻抗，必要时按目标叠层重新综合。参考图中的尺寸符号对应参数表。先按候选尺寸出新预览，审阅后再走建模流程。
4. `reference` 仅列出参考设计。`unanchored` 表示缺少数值参考频率。此时先取原图，补充来源可靠的参考频率和至少一个已知长度后再预测。避免按插图像素推算绝对长度。

示例库是本机安装提供的一个子集。没有匹配条目时，核对名称与筛选条件，再从有权限的 Magus 设计页或用户资料取得原图与参考参数。保留来源、型号、单位和工作频率。原始数据库、图片与私人设计仅供本地使用，发布包只含读取工具和通用示例。

## 补充本地参考

将参考表按库中 `referenceparameters` 字段的结构整理成 UTF-8 JSON。示例数值仅用于说明输入格式。图片放在 JSON 同一目录。长度以米、频率以 Hz 输入，程序统一输出 mm 和 GHz。该入口也可在没有 CST 安装的电脑使用。

```json
{
  "displayName": "Example",
  "referenceValue": "frequency_centre",
  "parameters": [
    {"name": "frequency_centre", "value": 5000000000, "unitType": "Frequency"},
    {"name": "length", "shortName": "L", "value": 0.02, "unitType": "Length"},
    {"name": "substrate_height", "shortName": "H", "value": 0.001, "unitType": "Length"}
  ],
  "sketches": [{"name": "top.png", "description": "Top view"}]
}
```

若已知完整频段，用 `frequency_minimum`、`frequency_maximum` 两个 Frequency 参数。有实测或设计依据时才设置上下限。上例在 10 GHz 的 L 预测为 10 mm。用 `cst api 天线尺缩 --brief` 查询 Python 入口。
