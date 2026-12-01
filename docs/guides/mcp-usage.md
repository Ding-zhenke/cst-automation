# MCP 使用

MCP 是可选客户端适配层。默认按 skill 调用 Python API 或所属会话 CLI 即可完成同一工作流；
不必为了建模、扫参或导出启动 MCP。服务层保留会话所有权与执行校验，详情见
[API 发现与接口选择](api-discovery.md)。按任务启用所需扩展，避免重复暴露所有 Python 方法。

安装 MCP extra 后可运行 `python -m cst_mcp`，由宿主 MCP 客户端负责启动 stdio 进程。服务不安装或修改用户级/全局 MCP 配置。

先通过 `get_capabilities` 查看当前进程实际注册的工具和会话操作，再用 `get_api_help`
查询方法签名与 `model_api` 白名单。场景到 SKILL、Python 和 MCP 的对应关系见
[API 快速发现](api-discovery.md)。这两类查询都不启动 CST，也不代表已验证原生能力。

默认工具只包含通用发现、工程/任务管理和 CSV 分析。所属会话工具需显式添加
`--enable-sessions --session-root <绝对路径>`；电路工具需添加 `--enable-circuit`。
`--check` 可在同样参数下查看实际注册状态并退出。会话启动与引用见
[持久会话指南](conversation_sessions.md)。启用会话注册会创建所选根目录，不启动 worker。
`run_simulation` 使用 MCP 进程内 RunService 队列；要在聊天结束后继续执行，需持久会话
worker 或独立后台 runner。安装 skill 插件不会自动安装 Python 运行库或启用这些 MCP 扩展。

通用工具包含 CST 能力发现、工程登记、已有工程求解、任务状态/结果读取、S 参数 CSV 分析和报告导出。写操作通过 `tpc_service.RunService`，MCP stdout 仅用于协议。领域包可在自有入口显式调用 `cst_mcp.register_tool(name, definition, handler)` 注册领域工具；未注册时不会导入拓扑或腔体代码。

调试时先将 `CST_AUTOMATION_WORKDIR` 指向可写的任务目录。`CST_AUTOMATION_BACKEND=fake` 可验证离线工具流；FakeBackend 会明确标记假结果。生产运行不要用 fake 结果代表 CST solver 输出。工具和 handler 协议见 [PUBLIC_API.md](../PUBLIC_API.md)。

`cst_mcp/tests/test_stdio.py` 使用真实子进程验证初始化、工具发现、结构化错误与 fake 任务完整链路，并禁止加载 CST SDK。安装 MCP extra 后可运行 `python -m pytest cst_mcp/tests/test_stdio.py -q`。该测试不验证真实求解；当前 CLI 只提供 stdio，没有网络传输入口。
