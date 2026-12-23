# 参数修改 → EM → HB 强制检查

本机制在会话提交入口和 worker 执行入口自动运行，不依赖助手主动调用检查脚本。
适用于同工程的数值独立参数 → 原生 EM → network HB 链；不是任意拓扑、
瞬态联合或原生多点 EM 扫描的通用认证器。

## 使用顺序

1. 完成初始建模、保存和审阅。在所属会话空闲时，将用户批准的参数规则、
   原生设置断言和数值门槛写入规格文件。规则来自当前工程，不能用示例默认值代替。
2. 用 `SessionManager.bind_workflow(session_id, credential, project_id, spec)`，或会话 CLI 的
   `bind-workflow --project-id <id> --spec-file <absolute-json-path>` 绑定。
   绑定不启动 CST。修改已有规格必须提供当前 `expected_revision`；忙碌时拒绝。
3. 通过原有 submit 提交 `set_parameters`，等待其成功回执，再提交 `solve`。
   若该任务失败但调用和刷新已返回并保存，且依据原回执、相同保存摘要、定向
   状态对应的审阅、完整的原生参数及必要实体读回确认同一基线，所属会话可按既有授权
   接续 EM，无需重复写参数。原任务保持 resolved/失败审计，不称 succeeded。
   `needs_reconcile`/`close_failed` 使用定向 reconcile；`ready` 且原回执证实
   `verified_returned_saved`、`known_saved_geometry=true`、无监测失败或未决操作时，
   记录原回执、同一保存摘要、工作流代次和只读核验作为审阅证据；`ready` 不支持
   reconcile，不得人为变更状态。两种路径的详细共同条件见
   [已审阅保存基线](../../skills/cst-simulation/references/saved-baseline.md)。
   `depends_on` 只接受 succeeded，不能把原失败任务作为依赖；在审阅完备的条件下
   可不声明该失败任务，仍必须遵守当前绑定规格、版本和执行前原生检查。
   此路线不认证几何、外部依赖、网格或求解，现场不明或证据不足时不放行。
   不把未来参数点和求解提前排入同一队列；输入代数变化会使旧排队请求失效。
4. EM 成功后，从该次实际数据生成数值分析报告，提交
   `accept_workflow_evidence`，参数为 `project_id/em_job_id/report_path`。
   此操作只读文件并存储证据，不取得 CST 工程。
5. 提交 `circuit`，`kind=solve`、`operation=run_task`，目标任务及设置须匹配规格，
   `reuse=never`，明确提供 `expected_results`。执行前重新读回参数、HB 原生断言，
   检查同一次 EM 的报告和全部数据文件摘要。

## 规格及证据

完整字段见 [公共协议](../PUBLIC_API.md#mandatory-parameter--em--hb-workflow-contracts)。
规格 `schema_version=1`，必需字段如下：

| 字段 | 内容 |
|---|---|
| `parameters` | 每个参数的固定 `value` 或 `min/max`，以及 `affects=em/hb` |
| `initial_values` | 绑定时所有声明参数的目标数值，使用工程原生单位 |
| `em_checks`, `hb_checks` | 非空原生断言列表，包含 `source/name/expected`，属性断言另含 `property` |
| `hb_task`, `hb_request` | 实际 HB/父任务名，以及 `mode=network` 等精确请求要求 |
| `evidence_rules` | 报告各数值指标的 `min/max`，不接受布尔通过标记 |

原生断言支持参数、Block 属性和 SimulationTask 属性。使用目标版本实际支持的
getter 和属性名；不可读会拒绝求解，不猜测或忽略。数值期望可带非负 `atol`。
参数表达式、别名、NaN、未声明参数和固定值变化会被拒绝。

绑定规格时只把当前任务确实必须强制执行、且存在可靠 getter 的条件放入
`em_checks`；不要把所有设置缺失都升级为硬门槛。用户明确豁免当前运行的
Direct、残差、局部网格、自适应或频率表独立读回时，未读回项按 warning 记录，
不因截图、getter 或 worker 升级等待本轮；所请求值不等于实测值。已绑定的
断言仍由现有代码严格执行，不能用文档豁免伪称它会自动跳过；如某个已绑定
断言确实冲突，需在会话空闲时按支持的规格更新流程处理。工程身份、参数、
不确定写入和重复提交保护保持有效，数值验收仍按实际证据分别报告。

报告必须恰含 `em_job_id/em_saved_digest/metrics/artifacts`。`metrics` 提供规格
要求的有限实数；`artifacts` 为非空列表，每项恰含绝对 `path` 和 `sha256`。
系统核对成功 EM 回执及输入代数，重算文件摘要和数值比较，并存储报告快照。
报告是可信分析输入：当前不独立重算拟合算法或证明整个频段的采样覆盖。
覆盖、无源性、拟合误差等指标应来自实际原始数据分析；不得编造数字以放行。

## 失效、失败和升级

EM 参数、几何及 EM 配置变动在写入前清除旧 EM 放行证据。重新运行 EM 也先清除
旧证据，即使新求解失败也不能沿用上一轮。仅 HB 参数变化保留匹配 EM，但强制
重新核对 HB 设置。失败写入仍按原会话规则保留不确定性，不自动回滚或重试。

绑定工程可使用专用会话操作 `configure_sweep` 配置原生 EM 序列。提交和执行检查归属标记、保存摘要及工作流版本/代次；配置作为 EM 变更使旧证据失效。原生执行写入序列、进行常规模型重建与消息检查并保存。INFO-only 消息在正常重建返回时可通过；WARNING、ERROR、未知消息或重建失败按原回执审阅。绑定工程拒绝 raw history、`model_api` 中的扫参配置方法以及非托管电路 study。

配置、运行和导出是三个操作。独立 MWS 通过 `solve` 携带 `sweep_config_job_id` 默认执行原生扫描，或显式选择 `mode="native_parameter_sweep"` 运行已审阅序列。受保护工作流仍按原工程逐点检查。后续运行须有用户授权和适用于该工程的原生执行途径；已有工作流不可绕过。核对实际原生运行记录和结果，正 Run ID 的存在、数量及其与预期参数组合的对应关系均须从已保存工程验证。

已保存的扫描结果可在许可宿主用 `Result.export_touchstone_sweep()` 读取并导出。无需启动 DE 或重新求解。导出按实际正 Run ID、参数组合、完整 S 矩阵与频率轴写逐点 SNP 和文件摘要，并须对照预期工况检查完整性。纯 EM→SNP 无需引入 HB 证据门槛。求解收敛和物理质量须另据求解证据判断。旧临时 EM/电路服务在构造 CST app 前拒绝已标记工程。

未绑定的原生会话可以直接提交单次 EM `solve`，不需要绑定规格；参数修改和
电路求解仍按各自规则处理。已绑定工作流的工程仍执行其既有检查。插件更新不会热更新
正在运行的 worker。旧 worker 缺少 `parameter-em-hb-v1` 能力时，新受保护请求
会被拒绝；原任务、状态查询和原回执不受修改。等现有任务完成且确认空闲后，
再按正常维护流程使用新 worker，不为本功能中断求解。

该机制防止服务入口的流程遗漏，不是阻止直接 SDK、手动 CST 或人为篡改文件的
安全边界；规格没有声明的工程条件也不会自动得到认证。离线测试和实机验收分开记录。

SDK 返回失败时，普通失败回执仍不能放行。仅对已保存结果与 SDK abort 矛盾的特定
情况，使用 [已保存 EM 资格核验](saved_em_qualification.md)；它保留原错误、独立读取
原生结果，不解除保护或触发重算。MOR/DC 与文件交接入口及明确限制见同页。

## EM-only contract (schema v2)

Standalone EM on a reviewed, unbound project may use `setup(path)` and `app.run()` without a session or contract. For optional guarded execution, bind `schema_version=2`, `mode="em_only"`, and exactly `parameters`, `initial_values`, `em_checks`, `evidence_rules`. Parameter rules must affect EM; all existing numeric, identity, digest, native-check, revision and invalidation protections remain. This contract rejects circuit solve/study and HB handoffs. Worker capability `parameter-em-only-v2` is required at execution; do not replace an active worker. A successful bind or offline test is not native solver evidence or convergence.
