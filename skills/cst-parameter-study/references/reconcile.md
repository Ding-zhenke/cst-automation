# 核对中断扫描的逐点记录

只核对已有工况时直接读取原结果。多批次续跑时，按原任务和当前要求核实基线、参数轴、单位、网表或模型、端口、激励、求解设置。把会影响比较的输入和提取规则共同计入 basis。先从当前要求独立生成 expected，再用原始回执填入 receipts。工况 ID 包含扫描参数及单位，跨批次保持唯一。切勿用当前文件反填历史摘要来证明它没有变化。

已有等效记录时直接使用。需核验很多文件时可将记录映射为下面的 JSON，放在结果目录，用当前 Python 执行 [check_cases.py](../scripts/check_cases.py) 并传入清单路径。脚本只读本地文件，示例的占位摘要会进入 review。

~~~json
{"basis":"input-v3","expected":["L=8mm","L=9mm"],"required_metrics":["gain_dB"],"receipts":{"L=8mm":{"basis":"input-v3","status":"complete","artifact":"a.csv","artifact_sha256":"替换为采集时的SHA256","metrics":{"gain_dB":-1.2}},"L=9mm":{"status":"running"}}}
~~~

verified 仅表示身份字段匹配、文件非空且摘要一致、指定指标为有限值。独立核对实际结果的工况、单位、求解收敛和性能。pending 先查原任务，review 回到原始数据和日志，extra 单独列出。缺回执不能证明未提交。退出码 2 表示有待核对项，任何分组都不会触发重跑。仅对确认缺失且已获准的点安排后续执行。
