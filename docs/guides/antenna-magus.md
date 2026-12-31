# Antenna Magus 结构检索与尺缩

先按拓扑、馈电方式和辐射方向选结构，再看频带与材料。用户已有尺寸、层叠或版图时保留这些约束。默认读取本机 CST 安装目录的 `Examples/antennamagus.db`，也可以指定另一份示例库。检索与导出全程离线，不启动 CST 或 Magus。

## 查找与取图

```text
cst magus
cst magus 端射 --band-ghz 76 116 --output-dir work/endfire
cst magus "rectangular patch" --frequency-ghz 2.45
cst magus --id 246 --band-ghz 76 116 --fixed-mm substrate_height 0.05 --output-dir work/patch
cst magus --reference my-design.json --frequency-ghz 10 --output-dir work/my-design
```

首行列出当前库的 ID。按标题与标签检索，每个词都需命中，支持常见中文别名。例中的 ID 只作示范，按实际检索结果选择。用 `--database PATH` 指定数据库文件。多个候选依次按已知频段包含、参考点一致、接近目标的尺缩值排序。多条结果在终端只展示摘要。导出目录须为新目录，包含以下文件。

- `index.html` 并排展示原始结构图，逐项对照参数符号、原值、候选值与来源。
- `parameters.json` 保留当前库的条目 ID、标题、标签、参考频率、倍率、原图名称、参数和提示。
- `*-view-*.png` 来自该结构的图纸附件。用原文件名匹配参考表中的视图，输出时重命名。保留图中原标记，缩放后的数值见表格。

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
