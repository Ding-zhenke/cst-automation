# T 求解器的 S 参数镜像组

在已确认互易、线性、单模的三维 EM 工程中，CST 的 S-Parameter List 将双向传输 `S(i,j)` 和 `S(j,i)` 放在同一参考行。镜像组至少要选两个不同的参考行。例如在四端口的左右反射下，若端口 1↔2、3↔4，则原生参考行 `3,1` 与 `4,2` 构成一组。`3,1` 与 `1,3` 单独组合只涉及一行。

## 准备当前工程的物理映射

记录镜面与单位，比较反射后的几何、材料及其方向、边界和激励条件。逐对核对实际端口身份、模式、阻抗、参考面和参考方向。离散端口可直接比较两端有序坐标，特别注意镜像后的端点 1 是否仍映到对端的端点 1。若反射引入相对负号、相移或模式混合，CST 这里的等值复制会丢失相位关系，保留独立激励。含泵浦的非互易 HB 需按其自身状态求两方向。

以 `mirror.json` 记录本工程全部物理端口，在镜面上的固定端口映到自身。`physical_basis` 填入实际核对过的工程和证据，`confirmed_equal_phase` 由操作者确认上述条件给出复 S 参数同相等值。以下是已完成核对的四端口示例。

```json
{
  "port_mirror": {"1": 2, "2": 1, "3": 4, "4": 3},
  "physical_basis": "四端口无源线性模型，x=0 镜面。已核对导体、介质、边界及两侧激励；四个 50 Ω 单模端口的有序端点、参考面和模式极性镜像一致。",
  "confirmed_equal_phase": true
}
```

## 生成与保存后复核

在含当前版本 `cst_automation` 的 Python 环境运行下列模块。第一条输出可提交到所属工程 history 的 VBA 片段，第二条从已保存工程的归档成员读取并输出 JSON。Windows 后台执行沿用技能索引中的隐藏启动器。

```text
python -m cst_automation.sparameter_mirror generate mirror.json
python -m cst_automation.sparameter_mirror verify mirror.json device.cst
```

Python 入口为 `generate_mirror_vba(spec)` 和 `verify_saved_mirror(path, spec)`，均在 `cst_automation.sparameter_mirror`。生成器先枚举互易参考行，再按端口映射求每行的镜像。只保留由两条不同参考行组成的组，各行按 CST 参考列的大号端口在前输出。示例中四组依次为 `(1,1)↔(2,2)`、`(3,1)↔(4,2)`、`(4,1)↔(3,2)` 和 `(3,3)↔(4,4)`。片段清除已有整张对称表、逐组写入并启用；配置前确认本次要替换的分组。

优先向 `verify` 传入正式保存的 `.cst`，也可传配套目录中的 `Model/3D/ModelHistory.json`。报告保留历史文件 SHA-256、开关和重置位置、原始命令及每组问题。若有原生 `Model.dsn`，同步检查端口编号覆盖和单模编号；独立历史若缺此文件，`port_inventory` 为 `null`。复核按顺序解析直接写入的字面量 Solver 命令，标记条件语句及无法解析的分组。后续重置会覆盖先前各组。返回码 0 表示最终历史与输入的镜像表和确认条件匹配，1 表示发现差异，2 表示输入或读取错误。

复核读到的是已保存的历史设置。要确认 CST 在某次运行中实际利用了镜像，从同一工程的 `Result/Model.log` 对照各段 `Stimulation at discrete port` 和 `Result is calculated due to symmetry conditions.`，分别列出实际仿真和由镜像补齐的端口。场监视器及探针需核对各自的激励来源。原生说明见 CST 2026 本机帮助的 *S-Parameter Symmetries* 和 *Solver Object*。
