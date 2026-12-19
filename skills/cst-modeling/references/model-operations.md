# 装配、坐标、材料和端口

本页补充容易选错的现有操作。以当前运行库真实签名及当前 CST 版本帮助为准；列出
方法不表示全部方法都已通过实机验收。会话只调用明确白名单，读回应与写模型分开。

## 轮廓与面特征

闭合平面轮廓可用 `create_polygon/create_circle/create_rectangle_curve`，空间折线
用 `create_polygon_3d/create_line/create_spline`。先建立曲线组；多边形闭合、平面
位置和轮廓方向都要由真实参数检查。

`extrude_curve(curve,name,thickness,component,material)` 中 curve 是完整的
`组:轮廓`，拉伸后轮廓会被删除（DeleteProfile=True）。需要再次使用时，应事先规划
副本或重新创建，不能在后续阶段继续引用已消费的轮廓。

`loft_curves` 依赖有序的多个截面；`sweep_curve` 区分路径与截面；`cover_curve`
生成面而不是有限厚度实体。`blend_curve/chamfer_curve/trim_curves` 是轮廓操作，
不与实体倒圆角 `blend_edge` 混淆。复杂参数需核对当前原生对象支持。

`extrude_face/rotate_face` 依赖当前拾取面；`trace_curve` 依赖目标命名曲线，并可能
消费曲线。先核对拾取对象和坐标，不仅看创建后的默认名字。

`create_triangular_prism` 的现有签名没有 component，内部使用 component1；其他
组件需明确 `change_component` 或基于轮廓构建，不能猜测 component 关键字。
三角形的 a 是边长，六边形的 a 是外接圆半径；`create_hexagonal_prism` 支持
component/curve。所有别名仍以真实签名区分。

## 布尔与对象生命周期

`add` 合并；`subtract(target,tool)` 从目标扣除工具；`intersect` 保留公共部分；
`insert` 用于保留材料/独立对象意图的插入。记录操作后的剩余名字、材料和体积。
需要工具复用时在消费前规划；不能仅因树上名字还在便断言拓扑/材料正确。

`boolean_imprint` 与倒圆角有自身前置条件。倒圆角须先拾取真实棱边；半径与扫描
极值检查局部曲率/净间隙。局部改删使用明确名字的 API，保留无关实体与历史。

## 变换、WCS 与拾取

`translate` 的 vector 是位移，`rotation` 的 center 是旋转中心；copy/repetitions/
unite 决定新对象及合并。`rotate` 是几何便利接口；旋转端口优先 `rotate_port`，
其 object='Port' 与 AutoDestination=False 不应被普通实体旋转替代。
镜像端口也要按 Port 对象与实际命名核对，不能假设组件前缀规则与实体相同。
自由波导端口 API 的范围是轴对齐面；斜置结构和端口应分别绕同一中心按同一角度变换，
同时核对 PortOnBound、模式方向和参考面。

`set_wcs_basis(origin,normal,u_vector)` 明确局部基；normal/u_vector 需有效且不共线，
不能依赖轴向缩写推测完整方向。`activate_global_wcs` 恢复全局。其他现有工具包括
align_wcs、set_wcs_origin、rotate_wcs、translate_wcs、store_wcs/restore_wcs。
WCS 操作影响后续创建，不能当成移动既有实体。

`pick_face/pick_edge/pick_vertex/pick_endpoint` 按编号选择；`pick_face_at/pick_edge_at`
按位置选择。几何改变会使编号变化，应读实际状态、清除旧拾取并重新定位。查询
get_face_id_from_point/get_picked_count 和 pick_face_auto 有原生 Pick 接口依赖；
未暴露时不能把 None 当成成功，也不应无界循环候选编号。

## 材料与单位

`create_material_custom(name,epsilon,mu,kappa,...)` 支持普通/损耗材料、可选 tanδ、
颜色及支持的色散系数。kappa 是电导率；颜色只影响显示。该接口材料单位固定为
GHz/mm，色散频率参数应按它转换，不能直接按当前工程单位代入。

`new_material` / `create_material` 只支持三个固定预设：`Copper (annealed)`、
`Silicon (lossy)`、`Quartz (Fused) (lossy)`，不是任意材料库名称的加载器。
未知名称会记录 `material_not_preset`，默认仍返回 `None` 而不创建材料；正常创建也返回
`None`，因此不能按返回值判断成功。自定义 `Copper` / `Quartz` 等名称用
`create_material_custom` 给明确物性，或按实际来源导入，不能传给预设接口后直接建实体。

库文件用 `load_material_from_file`；`list_library_materials` 只列安装材料库，不列当前
工程已定义材料。文件读取必须在已授权路径内，核对来源、实际导入名称和返回的失败状态。
这些入口并非都已在会话 `model_api` 白名单中；先按[API 路由规则](api-selection.md#session-routing-and-fallback)
检查当前运行库，缺路由时补显式路由，不另连工程。不要把未找到材料静默替换为真空。
全张量接口另核对 epsilon/mu 的实虚部、坐标轴、损耗约定和求解器兼容性。

`change_material` 改实体赋值；`change_material_color` 改显示；`change_component`
改分组。扫描电导率前必须检查材料 Kappa 引用扫描参数（例如符号 sigma），只创建
同名工程参数而材料仍为常数不会产生有效材料扫描。

## 磁导率与旋磁材料

按输入物性选择接口。修改已有材料时先读原定义和坐标系，保留已有的参数依赖。

| 输入 | 建模接口 | 需要核对的设置 |
|---|---|---|
| 标量相对磁导率 | `create_material_custom` | `mu` 为相对磁导率，`kappa` 为电导率。材料色散系数按该接口的单位填写。 |
| 已知复相对磁导率矩阵 | `create_material_tensor` | 全局 x、y、z 顺序的 3×3 矩阵。按实部 + j 虚部输入，封装负责转换 CST 的虚部符号。用复常数时省略 `mu_imag`。用频变表达式时分别给实部和虚部，公式变量 `f` 按 Hz 取值。 |
| 同时给定介电与磁导率张量 | `create_material_full_tensor` | 分别核对两个张量的分量、频率变量和轴向。 |
| 旋磁铁氧体模型 | `create_material_gyrotropic` | `larmor_omega`、`gyrotropic_omega` 使用 rad/s。普通频率先按 Hz 换算为 2πf。`damping` 无量纲，`bias_direction` 为全局坐标下的单位向量。 |

张量公式先核对求解器与网格支持范围。CST 2026 的 Tensor formula 使用通用频域求解器和四面体网格。检查用户给出的偏置方向与非对角项符号。材料保存后按[材料前置检查](port-material-review.md#材料前置检查)区分材料定义、实体赋值与快照读回。

## 边界、背景、端口与监视器

### 边界与背景

`boundary` 分别设置 xmin/xmax/ymin/ymax/zmin/zmax；核对坐标面名和对称性。
`set_background` 的材料名只对支持的背景映射有效；背景不是任意 Material 指派，
未知介质须按 API 给 epsilon/mu，边界 open 不等于背景材料 Open。

场监视器 `monitor2d` 在省略范围时可能查询模型包围盒，`create_field_monitor` 按类型和频率建监视器。F 求解器 Single/Automatic 采样行及自适应频点另按其频率表核对。

### 端口创建与替换

结合端口旋转、模式极化、参考面和实际几何选择端口。

`create_waveguide_port_free` 用显式空间范围。范围引用工程参数或公式时，默认使用
`parameterized_ranges=True`，例如 `xrange=("L/2", "L/2"), yrange=("-Pw", "Pw"),
zrange=("-t", "h+Ph")`，并先定义这些参数。显式 False 保留旧 VBA 写法。
旧版运行库显式传 True。核对生成命令中符号范围为带引号
的 CST 表达式，再按原生读回和已授权参数变化检查端口是否跟随；命令文本本身不证明
实际端口正确。常规 `create_waveguide_port` 依赖面/范围设置。
`create_discrete_port` 依赖端点及电压方向；`create_lumped_element` 表示电路
负载，不是传播模式端口。Floquet/cable、源和场源也有已有 API，但仅在需求匹配、
当前版本支持、会话路由明确时使用；不为补能力列表给普通两端口器件添加无关激励。

`create_discrete_face_port(r0,id_val,*,label,monitor,invert_direction,p1,p2)`
通过已有两条有序拾取边创建线性面端口。先 `pick_clear`，再两次 `set_edge` 或
实际棱边拾取，最后创建；`p1/p2` 是 picked=True 的参考坐标，不是自由空间端点，
CenterEdge=True。省略时参考坐标为零、标签为空、monitor=True、invert_direction=False；
转换已有端口必须显式传入审阅过的原属性，不能把这些默认值当成“保留”。
fold 仅接受空值，官方 FacePort 对象无已核实的 Folder 命令。

会话需 `picked-face-port-controls-v1`；旧 worker 在入队前拒绝，不为加载更新中断求解。
这是创建入口，不是带前后读回的自动转换事务。官方 edge→face 宏可作为同编号 Create
及 Pick.AddEdge 的命令依据，但其遍历全部端口、固定 Monitor=False/InvertDirection=False
不能直接用于保留其他端口的任务。单端口转换先记录原编号、标签、阻抗、监视和有向端点，
核对两边对应顺序；之后核对目标类型/属性/端点及其他全部端口不变。原生读回缺失时
保持未验证，不从 API 返回、默认坐标或 history 文本推断方向保持。转换属于拓扑修改，
先保留所需结果，重新验收 EM；接口可用不表示已批准主工程转换。
0.3.48 独立夹具已观察到同编号转换及原生保存缓存的目标属性/其他端口保持；
同编号覆盖会触发 WARNING，任务仍为 failed/review_required。不得屏蔽该警告或
将保存缓存证据扩大为几何、重开、网格或求解通过；具体边界见 docs/VALIDATION.md。

已有离散/波导端口改成同编号波导端口，用 `replace_port_with_waveguide(id_val,
settings, expected_type=..., preserve_ports=...)`。必须给全部数值坐标范围、朝向、
模式数及布尔 port_on_bound；此版本不接受符号坐标。保留端口用编号字符串→类型映射。
批次只能含此替换方法，目标编号不重复且不能同时列为保留端口。它先读原生编号、
类型和模式数，查询不可用时在删除前拒绝；替换后及完整重建后再核对。所属 worker 需要
`port-replacement-readback-v1`；正在求解的 worker 保持原版本。此为拓扑编辑，
先归档需要保留的结果。部分失败不得盲目重放，按回执查现场。
编号/类型/模式数一致不证明截面、边界兼容、模式场、模式阻抗或保留端口电气可用；
这些必须另行验收。模式阻抗与导出矩阵归一化阻抗分开记录。

## 微带接触边

矩形接口在两块导体上各取一条平行直边，边长取实际接触宽度。在 CST 先清除拾取，
依次拾取两条边，再从 Simulation → Sources and Loads 打开 Discrete Port 或
Lumped Element，检查预览中的跨接面、方向和端接属性。在频域四面体求解中，
离散面端口在整个面上激励和监测。其他求解器应核对对面端口的支持。

微带沿 x、线宽沿 y、两侧金属上表面同高的串联断口可按以下顺序定义。
这里选金属上棱作为接触面，传给 `pick_edge_at` 的坐标位于横向棱的中点。
在预览中标明选择的高度、两侧接触长度和 A/K 映射。

```python
left = ["-gap/2", 0, "sub_h+metal_t"]
right = ["gap/2", 0, "sub_h+metal_t"]
app.pick_clear()
app.pick_edge_at("strip_left", *left)
app.pick_edge_at("strip_right", *right)
app.create_discrete_face_port(50, 3, p1=left, p2=right)
```

若此处由 3D 直接加载串联 RLC，最后一行换成
`app.create_lumped_face_element("Load", r=R, l=L, c=C, p1=left, p2=right)`，
R、L、C 分别以 Ω、H、F 表示。端口替代再到原理图接回二极管时，断口只建面端口。

板端馈电的外部微带离散面端口放在基板边缘。对沿 x、以原点为中心且金属与板端齐平
的微带，端口截面为 `x=±板长/2`。选信号带底部横边，以及地顶面上与线宽等长的
对应边段，保留原信号与回流顺序。预览中分别标出基板端面和空气域开边界，读回两端
实际 x 坐标。仅当设计明确采用板内馈电时，再按指定内缩量设置截面。
器件内部的浮置结端口依然跨在实际焊盘断口。
变线宽、间隙或接触位置后，复查两边仍落在目标导体、跨接面宽度随参数变化、
端口方向和原理图双端映射。指定阻抗和中心坐标读回只能验证相应属性。

## 离散端口原生只读

0.3.66 的所属会话 `inspect` 支持以下 params，经现有
`SessionManager.submit` 或所属会话 CLI 提交：

```json
{"project_id":"原工程ID","native_readback":true,"parameter_names":[],"solid_names":[],"discrete_port_ids":[1,2,3]}
```

填写真实目标编号（1–1000 个不重复正整数），空参数/实体清单避免无关枚举。
worker 需 `discrete-port-readback-v1`；旧 worker 会拒绝，不为读取而中断仿真升级。
在已授权、同一 SDK 线程持有 app 的底层维护代码中，可直接使用
`cst_solver.simulation.discrete_ports.read_discrete_ports(app, port_ids)`；它不负责
连接或恢复工程，不能另行 attach 绕过所属会话。

官方 GetCoordinates/GetProperties 的 Python 包装只传编号，分别返回
`(success,x0,y0,z0,x1,y1,z1)` 和
`(success,type,impedance,current,voltage,voltagePortImpedance,radius,monitor)`；
GetLength 返回几何长度，**不是** GetGridLength 的网格长度。坐标、radius、长度使用
工程几何单位；阻抗为 Ω，其他数值原样保存。按端口类型有些属性不生效，不能强行解释。
回执保留 raw 及具名字段；查询错误位于 native_readback.errors，不返回部分快照。

不依赖 ModelCache/Model.mif 或 DPT，不生成缓存、写 History、保存、建网格或求解。
比较基线时核对编号、项目摘要和单位，逐端口比较实际坐标/属性；长度和端点距离可
作为工程对照，但不将其等同于接触、面端口形状、方向、模式阻抗或数值验收。
2026-11-12 所属工程报告十个端口原生读回与原基线一致；其中 P1/P2 为 100 Ω，
不是默认 50 Ω。随后 35/25 nm 两组已完成工程的 finished_native_review.native_ports
明确记录公共 read_discrete_ports 路径；两组均返回全部十端口，原坐标/阻抗与基线
一致且无需缓存。此为本机 CST 2026 的公共底层 reader 验收，不认证其他版本/端口
类型，也不代替 所属会话 路由实机验收、网格收敛或 HB 输入资格。

## 外部几何与设置边界

已有 import_sat/import_dxf/import_step/import_iges/import_stl/import_subproject，
需要实际文件、单位和依赖核对；不经通用 model_api 接受任意路径。优先几何 API
构建可参数化的基础体，外部几何只用于已有真实资源或当前任务需要的表示。

旧 set_mesh_auto/set_mesh_properties 以六面体语义为主；旧 configure_mesh_adaption、
set_mesh_shape/set_mesh_region 存在未受当前官方对象支持的命令，不作为 F 四面体方案。
用专用 configure_tetrahedral_mesh/configure_fd_frequency，先做电尺寸/成本决策。
通用 kwargs 原生命令设置器不是已有类型化 API 的替代品。
