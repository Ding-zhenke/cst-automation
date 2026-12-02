# 固定载波下复用 CST 单端口场与 ADS HB 入射波

## 可执行入口

在已保存且空闲的所属工程上使用 Python API
```python
from cst_automation.carrier_field import export_field_basis

basis_file = export_field_basis(app, basis_spec, new_output_folder, grid=sampling_grid)
```
传入已绑定的空闲 app，并在 basis_spec.project_sha256 提供已核对的 .cst 文件哈希。脚本核验已打开工程、原生已存 Run ID、树叶频率与单端口激励。多正 Run ID 工程先从明确选定的运行导出场，再离线合成。树叶裸频率默认按 GHz，其他工程单位使用 tree_frequency_unit。CSV 端口用物理名称时，用 native_port 对应原生数值端口。采样可用固定步长 step，或使用
`{"bounds":[xmin,xmax,ymin,ymax,zmin,zmax],"counts":[nx,ny,nz]}` 指定同一三维区域，坐标使用工程长度单位。每个方向至少两个采样位置。固定区域导出使用三维视图并关闭切面显示。使用所属 worker 时也可通过原有 `export_complex_field_ascii` 按叶导出已有场，再给每列填入相对 path。该 worker 操作支持 step，三轴区域参数属于 Python app 接口。

基场描述示例（写为 JSON，用工程实际值替换示例）。em_id 应标识同一端口定义、线性网络和参考面，例如矩阵内容摘要及端口图版本。run_id 记录已核对的结果身份。a_ref 由该列激励读回，使用复数的实部和虚部。对有多模入射的工程另行按模式建立完整映射，这个脚本的输入为每个物理口一个模式。

    {"em_id":"network-revision","run_id":1,"project_sha256":"<saved .cst SHA-256>","frequency_GHz":10,
     "reference_wave":"peak","field_phasor":"peak",
     "ports":[{"port":"1","mode":1,"reference_ohm":50,"a_ref":[1,0],
               "tree":"2D/3D Results\\E-Field\\e-field (f=10) [1]"}]}

列出全部物理口。在已确认入射为零的口可留空场文件，权重 CSV 仍需有该口的复零记录。已有 CST ASCII 可直接填 path，选填 sha256 校验归档文件。各列需要相同物理频点、相量约定、坐标系和网格；E/H 读取三个复分量各自的实部与虚部，K 也支持原生面元面积。重复面元具有相同空间键及相同分量时保留全部面元；键相同而分量不同需要额外面元身份。

每个工况各写一个 case.json，csv 相对该文件解析。

    {"em_id":"network-revision","direction":"forward","frequency_GHz":10,
     "wave":"peak","csv":"carrier_waves.csv"}

CSV 列为 direction、port、frequency_GHz、reference_ohm、a_re_sqrt_W_peak、a_im_sqrt_W_peak；RMS 波使用相应 rms 后缀。可另指定 drive_port 使该方向驱动相位为零。归一化采用 a/a_ref。得到与实际选定叶一致的 E、H 或表面 K，含三分量复矢量、幅值、坐标和输入哈希。可选原生对照须与基场同一运行、激励条件和相量基准。

    python -m cst_automation.carrier_field basis.json case.json combined.npz --native-reference combined_native.txt

插件内可直接用 [carrier_field.py](../scripts/carrier_field.py) 和带 NumPy 的解释器运行相同命令。NPZ 的 field 为 N×3 复数组，magnitude 为复矢量模，receipt 为 JSON。原生对照输出逐分量最大绝对差和未加权相对 L2；表面 K 的面积加权误差另列。弱场和重复面元附近的局部差异按实际数据解释。

目标是得到某一泵浦工况下、指定物理频率 $f_0$ 的复数电场。三维 EM 块是线性、时不变的多端口，几何、材料、边界、端口模式及参考定义保持一致；泵浦和非线性元件位于 ADS HB 电路中。改变泵频、泵幅或电路偏置时，复用 $f_0$ 的场基，只更新对应工况的入射波。若偏置改变了三维材料或结构，则选用改变后模型的矩阵与场基。要看泵浦本频或某条边带，用该物理频率的场基。

## 准备一次单端口复数场

1. 列出 CST 物理端口及模式、ADS EM 块引脚、离散结口 A/K、有向电压和参考面，记录每口的参考阻抗。对每个可能有入射的端口模式 $i$，用独立单位入射激励，其余模式按各自参考阻抗匹配终接。保存 $f_0$ 的复矢量场 $\mathbf E_i(\mathbf r)$ 和该列实际复入射幅值 $a_{\rm ref,i}$（模、相位、波量单位和峰值/RMS 定义）。以工程激励记录确认归一化。例如 CST S 参数端口采用峰值入射波时，$1\sqrt{\rm W}\angle 0$ 对应正弦峰值功率 1 W、平均功率 0.5 W；RMS 入射波为 $1\sqrt{\rm W}\angle 0$ 时，平均功率为 1 W。计算 $a_i/a_{\rm ref,i}$ 前统一分子和分母的波量约定。
2. 优先复用已有监视器结果；需要导出时按 [CST 复数场导出](../../cst-results/SKILL.md)选择对应端口激励的完整结果树叶。记录工程、EM 运行身份、频率、激励和导出回执。截面图可从各次导出的复数网格选取同一平面。按同一坐标系逐点对齐，保留 $E_x,E_y,E_z$ 各自的实部、虚部及单位（如 V/m）。统一相量符号、场的峰值或 RMS 约定。
3. 逐工况、逐方向判断各口在 $f_0$ 的入射。只有确定为零的端口才可省去其场基。以两个 RF 口、八个结口、两个控制口为例，若两控制口在载波处匹配且无外加入射，两向可共用两个 RF 口和八个结口对应的十列，按物理端口映射选取。若控制网络会反射载波或送回混频分量，纳入相应控制口，两口都可能有入射时共十二列。匹配端口有出射波仍可满足零入射。场基齐全的工况可先交付，其余工况列明所缺端口。

## 按泵浦工况和 RF 方向取权重

从已保存的 [ADS HB 数据集](../../keysight-ads-results/SKILL.md)读取对应工况；确需补算时只运行获准的工况。记录网表、数据集、泵频/幅度/相位、偏置、RF 方向及实际激励。HB 使用的完整 $S(f)$ 应覆盖 RF、泵浦及参与求解的混频边带，并满足该电路的 DC 建模要求。场基只须覆盖所画的输出频率。

按目标**物理频率**和实际混频索引选取朝 EM 块入射的复数功率波 $a_i(f_0)$。泵频改变后重新核对频率与索引。遇到同频混频项，按数据集定义取已合并的物理相量，或相干相加独立贡献；已聚合项只计一次。每个方向和工况单独保留权重及相位参考。

- **有端口波**时，直接读取 EM 块各引脚的入射波，核对探针方向及波归一化。外部源的设定功率、二极管电压幅值或 dB 传输量都缺少合场所需的端口信息。
- **有复数电压和电流**时，取引脚对同一参考端的 $V_i$、流入 EM 块的 $I_i$。对正实参考阻抗 $R_i$ 和 RMS 相量，$a_i=(V_i+R_i I_i)/(2\sqrt{R_i})$，$b_i=(V_i-R_i I_i)/(2\sqrt{R_i})$。正弦峰值相量先同除 $\sqrt{2}$ 转为 RMS。若探针电流指向负载则先反号；结口同时核对 A/K 及电压参考。
- **只有各端口复电压**时，在上述约定下令 $D=\operatorname{diag}(\sqrt{R_i})$，用同序、同参考面的完整 $S(f_0)$ 解 $(I_N+S)a=D^{-1}V$，其中 $I_N$ 是单位矩阵。检查秩、条件数和残差；当电压不足以稳定区分入射与出射时，从 HB 取独立电流或端口波。参考阻抗为复数、或 CST 与 ADS 的波定义不同时，先按两端实际约定转换到场基的归一化与参考面，再计算权重。[功率波定义](https://doi.org/10.1109/TMTT.1965.1125964)

## 合成、绘图和验收

在每个空间采样点按复数矢量计算

$$
\mathbf E(\mathbf r,f_0)=\sum_i \frac{a_i(f_0)}{a_{\rm ref,i}(f_0)}\,\mathbf E_i(\mathbf r,f_0).
$$

可离线对齐数组后逐分量求和，也可在 CST 三维 **Combine Results** 中按端口输入同一组系数的模和相位，核对顺序、相位单位与归一化设置。Design Studio 的原生自动合场使用 AC 或 Transient 任务的电路激励；对外部 ADS HB，显式交接复数系数和场基身份。仓库通用 `combine_results` 的运算列表没有逐端口复权重参数。

先合成，再取所需图量。固定相位图用 $\|\operatorname{Re}(\mathbf E_{\rm peak} e^{j\phi})\|_2$，RMS 场先转为峰值。跨工况比较可将各方向指定参考面处的 RF 驱动相位设为零，对该工况全部权重统一乘 $e^{-j\arg(a_{\rm drive})}$，图注注明“相对各自 RF 驱动”的相位。要求同一绝对时刻时，使用共同的时钟和相位原点；所需相位参考缺失时标明待补。若展示复矢量幅值，使用 $\sqrt{|E_x|^2+|E_y|^2+|E_z|^2}$ 并标注峰值或 RMS 约定。对照图使用相同坐标和色标。图注写明“带泵工况下的目标频点场”、频率、方向、泵浦条件、图量及单位。

保留场基运行、端口映射、各列归一化、HB 运行与所用矩阵文件身份。将场基对应的 $S(f_0)$ 与 ADS 实际使用的矩阵在相同端口顺序、阻抗及参考面下逐项复数比较，核对 EM 与 HB 各自的收敛记录。优先在弱透射方向比较 $b_{\rm pred}=S(f_0)a$ 与独立读取的 HB 出射波，报告复数差和绝对误差；波幅接近数值底限时注明可分辨范围。从同一个 $S$ 和 $a$ 算出的两份 $b$ 只算代数自检。若已有同条件独立直跑场，按同一网格、相量和归一化比较复矢量。缺项或矩阵收敛存疑时，将该工况标为待核验并指出原因。
