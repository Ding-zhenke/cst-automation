# cst-automation

**让 AI 帮你画出 CST 模型、运行电磁仿真、读出 S 参数，也能在 Keysight ADS 中搭电路、做谐波平衡分析。**

**简体中文** · [English](README.en.md)　|　[动手试一个例子](#用一份-csv-开始) · [接入 Codex](#接入-codex) · [全部技能](skills/README.md)

[AI 查找 API：场景、签名与所属会话路由](docs/guides/api-discovery.md) · [超表面设计与结果复评](skills/cst-metasurface-review/SKILL.md)

用 `cst scaffold list` 查看[建模、扫参、S 参数分析和项目清单模板](docs/guides/api-discovery.md#可复用脚手架)。用 `cst api 扫参 --brief` 快速查找接口。

## 从需求到可编辑的工程

选天线时，用 `cst magus 端射 --band-ghz 76 116 --output-dir work/endfire` 同时查找本机 [Antenna Magus 专业版结构图和示例参数](docs/guides/antenna-magus.md)。用 `cst magus --professional --output-dir work/professional` 生成可筛选的专业版图册。已有数值参考的条目支持频段匹配与尺缩。

| 想做什么 | 入口 |
|---|---|
| 从 .blend 制作整机展开、分件标注、芯片与金丝特写的循环 GIF | [爆炸动画与分镜方案](skills/cst-blender/references/animation.md) |
| 复用已有 .blend 绘制三维爆炸图、金丝或器件特写、只换局部材质 | [场景复用与 JSON 方案](skills/cst-blender/references/views.md) |
| 从已有 CST 工程导出分件实体到 Blender | [后台保存和重开 .blend](skills/cst-blender/SKILL.md) |
| 从几何参数画三维结构示意图、剖视或局部图 | [自动检测 Blender、Python 回退与场景复用](skills/cst-blender/references/structure.md) |
| 画 PCB 或封装爆炸图 | [PCB 和 BGA 可编辑模板](skills/cst-figures/references/exploded-view.md#初始化可复用项目) · [建模时的同层 Add](skills/cst-modeling/references/geometry-review.md#同层实体合并) |
| 用 Python 直接控制 CST，试一个固定尺寸或公式 | [Python API](docs/PUBLIC_API.md) 和 `python -m cst_automation api create_brick` |
| 让 Codex 按个人建模规则分阶段建模、读回、纠错 | [建模流程与 CLI 示例](docs/guides/model_flow.md) 和 [建模技能](skills/cst-modeling/SKILL.md) |
| 让后台持续建模、暂停或恢复、处理失败草稿、退出空闲 DE | [0.4.1 任务 CLI](docs/guides/task_cli.md) 和 [无人值守恢复](docs/guides/build_recovery.md) |
| CST 内部场路联合，或把 EM 网络送到 ADS | [场路交接检查](docs/guides/cosimulation_handoff.md) |

Python API 提供操作，Schema 描述数据结构和约束，CLI 是命令行入口。Codex 按技能选流程，用 CLI 或 Python 访问同一会话。
[旧 MCP 入口迁移表](docs/guides/mcp-migration.md)保留旧工具到现有接口的逐项对应。

### 0.4.1 后台建模与报错纠正

> 按我审阅过的设计，在同一个 CST 会话里分阶段建模。错误草稿可以丢弃，按原设计修正后再试。只建模，完成后核对材料和体积，保留最终工程。

Codex 用一份计划启动，按[实际报错修改建模源码](docs/guides/task_cli.md#报错后修改源码)，重新生成并核查计划，在同一任务中继续。动态纠错按进展判断。单独运行 CLI 时，遇到需要编辑源码的错误会留下可接续的诊断记录。

安装后运行 `cst --help`，或在源码目录运行 `python -m tpc_service.sessions.task_cli --help`。[示例](docs/guides/task_cli.md)包含预览、摘要和命令参数。用 `build` 提交整份计划，`status` 查进度，`watch` 跟踪。关闭观察终端后调度进程继续工作。用 `stop` 请求暂停，`resume` 接续。确认过程草稿已用毕才运行 `clean`。开启 `--recover-draft` 的过程工程也会在清理时删除成功草稿，正式工程请使用明确的 `--working-path`。
[超表面场路联合](skills/cst-metasurface-cosimulation/SKILL.md)覆盖二极管处端口化、原理图加载、
3D 结构参数逐点更新及完整 S 矩阵导出；场图需另有对应结构的复场基和加载态激励。

如果你有一份 S 参数 CSV，可以直接问「哪些频率满足匹配要求？」。如果你要建一个波导，可以先让 AI 画出两个端口的位置和方向，审过图再写入 CST。下面的例子给出了可以直接发给 Codex 的指令，以及应该收到的图、工程和数据文件。

## 用一份 CSV 开始

在 Codex 中打开本仓库，使用已安装核心包和绘图依赖的 Python 环境。第一次使用可先按下方的[安装步骤](#接入-codex)准备。这一例只需仓库自带的合成样本，可以在没有 CST 或 ADS 的电脑上完成。

> 读取仓库根目录的 `fake_sparams_job.csv`。用 `freq_GHz` 作横轴，找出 `S1,1` ≤ −10 dB 的所有连续采样区间，列出起止频率、带宽和最低点。用 Python 画出原始采样和阈值，在图上标出合格区间。再导出 HTML 报告和逐点 CSV，把文件路径给我。

![81 个合成 S11 采样点，曲线在 325 至 335 GHz 满足 −10 dB 阈值，谷值在 330 GHz](docs/images/readme-s11-band.png)

这份样本以 1 GHz 为步长。**325–335 GHz** 之间共有 11 个合格点，按两端之差计算带宽为 **10 GHz**。最低点在 **330 GHz，为 −17 dB**。换成自己的文件时，给出频率单位、列名和判据即可。[查看示例 CSV](fake_sparams_job.csv)

<details>
<summary>查看这个例子实际导出的 HTML 报告截图</summary>

![HTML 报告截图，Qualified bands 表列出频带端点、带宽、采样点数及幅值范围](docs/images/readme-report.png)

Codex 使用 `cst_automation.recipes.analyze_s_parameter_file` 分析频带和局部极值，并在指定目录写出 JSON、HTML 和逐点 CSV。调用只返回摘要和产物路径，完整数据保存在文件中。报告中的 *Qualified bands* 表可与图上的阴影区间核对，CSV 保留逐点数值。

</details>

<details>
<summary>用 Python 复核同一个结果</summary>

在仓库根目录运行下面的代码。输出依次是合格区间的起点、终点、最低点频率和最低值。

```python
from cst_automation.curves import contiguous_bands
from cst_automation.analysis import read_series_csv

samples = read_series_csv("fake_sparams_job.csv")
bands = contiguous_bands(samples["freqs"], samples["columns"]["S1,1"], threshold_db=-10)
for band in bands:
    print(band["fmin_ghz"], band["fmax_ghz"], band["best_freq_ghz"], band["best_db"])
# 325.0 335.0 330.0 -17.0
```

</details>

## 让 AI 参与建模和仿真

对一个实际工程，说清楚 **输入在哪里、这次做到哪一步、用什么核对结果**。例如「先给我看端口图」「现在可以运行一次」「只读已保存的结果」会让 Codex 选择不同的操作。

### 先看端口怎么放，再建波导

> 我想建一个真空矩形直波导，内截面 22.86 × 10.16 mm，沿 x 方向长 50 mm，四侧为 PEC 壁。两端各设一个单模波导端口，工作频率 8.2–12.4 GHz。先给我尺寸图，标出每个端口所在的面和指向波导内部的激励箭头，等我审图。

![矩形波导的参数预览，标出 50 mm 长度、端口截面和两端向内的激励方向](docs/images/readme-waveguide.png)

审图时先看截面的宽、高是否对应你想要的方向，再看 P1 是否从 `x = 0` 指向 +x、P2 是否从 `x = 50 mm` 指向 −x。图中展示的是写入工程前可交付的参数预览。[波导尺寸与坐标表](docs/REAL_CST_ACCEPTANCE.md)

**审图后可以继续说**

> 按刚才的预览创建并保存 CST 工程，读回两端口的位置和方向，把工程路径和读回值给我。这一步做到建模为止。

> 现在可以运行这份已审阅的工程。完成后给我本次 Run ID、原生求解日志和 S11、S21 幅频曲线。如果中途停下来，沿用原任务查状态，告诉我停在哪一步。

隔天继续时，把会话引用和 job ID 发给 Codex，就可以查回同一工程的任务状态、日志和结果。[建模技能](skills/cst-modeling/SKILL.md) · [求解技能](skills/cst-simulation/SKILL.md) · [会话与任务状态](docs/guides/conversation_sessions.md)

### 把已有 CST 扫参结果交给电路设计者

> 我的两端口微带线工程在 `<工程路径>.cst`，结果已保存，端口顺序是输入、输出，原始参考阻抗为 50 Ω，频率单位 GHz。只读已有运行，按正 Run ID 把每个线宽的完整复数 S 矩阵导出到新目录 `<导出目录>`。给我参数和文件的对照表，检查每个文件的频点数和频率范围。

Codex 可以通过 `Result.export_touchstone_sweep` 交付每个工况的 `run_<id>.s2p` 和 `manifest.json`。在仓库的微带线实机验证中，同一工程的 1.7、1.9、2.1 mm 三种线宽分别对应 Run 1、2、3。每个文件都含 1–6 GHz 的 1001 个采样点和四条复数 S 参数，文件哈希与清单逐一匹配。[导出接口](skills/cst-results/references/exports-and-history.md) · [实机验证记录](docs/VALIDATION.md)

### 把 ADS 计算分发到多台机器

使用 [UU 自动分发](skills/keysight-ads-simulation/references/uu-batch.md)时，从主机一次发出独立工况，远端后台启动 ADS，完成后主机自动取回 `.ds`、日志和状态。已有共享目录的环境也可用[共享目录批处理](skills/keysight-ads-simulation/references/batch.md)。

### 用 ADS 验证双音混频器

> 用仓库的 ADS 混频器示例，在新目录 `<工作区路径>` 搭一个可编辑的二极管混频器。LO 设为 1 GHz，RF 设为 1.1 GHz，运行谐波平衡（HB）并生成报告。请从结果数据集找到 100 MHz 差频分量，列出实际频率、幅值和单位，给我原理图所在的 cell、数据集和频谱 CSV。

这个例子通过 ADS 自带的 Python API 搭建 `Mixer_HB` 原理图。1.1 GHz − 1 GHz 给出预期差频，实际幅值从求解生成的 `simulation/Mixer_HB.ds` 中提取。示例脚本的 `--with-report` 选项还会生成频谱 CSV 和中文报告。运行需要本机 ADS 及相应许可证。[混频器示例脚本](skills/keysight-ads-simulation/scripts/mixer_smoke_test.py) · [ADS 运行环境](skills/keysight-ads-simulation/references/environment-and-compatibility.md)

### 在 ADS 中用理想 Bias-Tee 加直流偏置

> 在新工作区 `<工作区路径>` 创建可编辑的 `Ideal_BiasTee` 和 HB 示例。功率源设为 4.75 GHz、16.0206 dBm、50 Ω，Vdc 设为 0 V。用独立的 1 V 直流源加偏置，输出接 50 Ω 负载。保存重开，核对三个引脚和网表，先不求解。

![理想 Bias-Tee 接线示意图，射频源经 DC_Block 隔直，独立 1 V 电源经 DC_Feed 接入 P3，P4 接 50 Ω 终端](docs/images/ads-ideal-bias-tee.png)

图中左侧的 50 Ω 是功率源内阻，`DC_Block` 将它隔离在直流回路之外。右侧的 50 Ω 是 P4 终端。图中 P3、P4 对地均为 1 V 的条件是偏置支路和控制线的直流压降均为零。示例将合路端直接接到 50 Ω 负载，方便单独检查偏置器。[封装脚本](skills/keysight-ads-schematic/scripts/ideal_bias_tee.py) · [引脚与接线说明](skills/keysight-ads-simulation/references/nonlinear-rf-workflows.md#ideal-bias-tee)

## 接入 Codex

**在源码仓库内使用。** 在 Windows PowerShell 中克隆仓库、创建虚拟环境并安装依赖，然后用 Codex 打开这个目录。Python 核心库支持 3.9+，真实 CST 连接还须匹配本机 SDK。下面安装核心与绘图依赖，不需要协议服务器或客户端注册。

```powershell
git clone https://github.com/Ding-zhenke/cst-automation.git
cd cst-automation
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e ".[plot]"
```

在 Codex 的第一个对话中输入这段话即可开始。

> 先读 `skills/README.md`，按我的任务选技能，使用仓库的 `.venv`。先从 README 的 CSV 例子开始，算出结果后把图和报告发给我。

**在自己的工程目录里使用。** 将仓库技能安装成 Codex 插件后，可以从其他项目调用同一套建模、仿真和结果读取指引。插件指导 Codex 选择操作，Python 运行库提供具体接口。真实 CST 操作还需要与本机 CST SDK 匹配的解释器和许可证，ADS 操作使用对应安装的 Keysight Python 环境。[插件构建与安装](docs/guides/codex-plugin.md) · [安装指南](docs/INSTALLATION.md) · [CST 环境诊断](docs/guides/cst_environment.md)



在同一解释器离线发现签名，再执行相应 API；发现命令不会启动 CST：

```powershell
python -m cst_automation api "CSV report"
python -m cst_automation analyze fake_sparams_job.csv --output-dir work/csv-report --metric "S1,1" --threshold-db -10
```

报告包含源文件 SHA-256、单位、判据和产物路径。模型写入、求解与恢复按[所属会话指南](docs/guides/conversation_sessions.md)复用原引用、工程和 request ID。

## 按任务找入口

| 你手里的任务 | 可以交付什么 | 从这里开始 |
| --- | --- | --- |
| CST 三维建模、网格、单次仿真 | 参数化工程、端口读回、原生日志、按 Run ID 读取的曲线 | [建模](skills/cst-modeling/SKILL.md) · [网格与频率](skills/cst-mesh-frequency/SKILL.md) · [EM 求解](skills/cst-simulation/SKILL.md) |
| CST 求解器设置 | 频域分段和自动采样、时域网格和稳态终止条件 | [频域 F](skills/cst-f-solver-settings/SKILL.md) · [时域 T](skills/cst-t-solver-settings/SKILL.md) |
| 扫参和结果归档 | 扫描设置、每个工况的 Touchstone 文件、参数清单 | [参数研究](skills/cst-parameter-study/SKILL.md) · [结果读取](skills/cst-results/SKILL.md) |
| CST Design Studio 场路联合 | 连接 EM 块的原理图、电路任务设置、静态 S 参数或瞬态结果 | [原理图](skills/cst-schematic/SKILL.md) · [电路任务](skills/cst-circuit/SKILL.md) |
| ADS 电路与版图 | 可编辑原理图、DC/SP/HB 数据集、原生数据显示页面、物理版图 | [原理图](skills/keysight-ads-schematic/SKILL.md) · [仿真](skills/keysight-ads-simulation/SKILL.md) · [结果](skills/keysight-ads-results/SKILL.md) · [版图](skills/keysight-ads-layout/SKILL.md) |
| 开发自己的 Python 流程 | 调用曲线分析和 CST API，复用任务服务及所属会话 worker | [Python 用法](docs/guides/python-usage.md) · [公共接口](docs/PUBLIC_API.md) |

如果你想把相同流程封装进自己的程序，`cst_solver` 提供 CST 接口，`cst_automation` 提供离线数据分析，`tpc_service` 负责排队与保存任务状态。

仓库保留了[场路联合实机记录](docs/CIRCUIT_LIVE_REPORT.md)和[时间步复核](docs/CIRCUIT_TIMESTEP_REPORT.md)。查找其他实测项目或排查运行问题，可从[验证记录](docs/VALIDATION.md)和[故障定位](docs/guides/troubleshooting.md)进入。开发与测试流程见[贡献指南](CONTRIBUTING.md)。本仓库采用 [MIT 许可证](LICENSE)。
