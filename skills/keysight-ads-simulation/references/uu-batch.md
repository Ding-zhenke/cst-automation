# UU 自动分发 ADS 作业

在发起机运行一次命令。主机分配网表，用 UU 原生后台文件面板逐台发包。每次送达校验通过后，独立的 UU 终端会话启动该机当前批次的 ADS 作业。发送下一台时，上一台可以继续计算。主机检查各机状态，自动取回已完成节点的结果。每轮终端查询和文件传输结束后释放本轮会话。

## 准备

- 发起机需要已登录的 UU Windows 客户端，安装 UU File Bridge 0.8.10。控制器依赖这个版本的 Python 接口。先读 UU 传输技能，按其要求检查 doctor、唯一在线目标、直连、面板保护和释放回执。使用受信安装。首次运行可由该插件准备自己的 Python 环境。
- 计算机需允许当前 UU 账号使用文件传输和终端，有可供 UU 使用的 Python 3.9+、ADS 及许可证、本次模型库、允许执行本地脚本的 PowerShell。优先使用 PowerShell 7。每台选一个已有的可写私有目录，使用短英文路径，支持字母、数字、下划线和连字符。每个批次会新建独立子目录。无需映射共享盘、安装 ADS 批处理服务或手动打开 ADS Main。
- 只对明确获准的设备、文件、远端启动和求解运行。确认网表和依赖可在目标机使用。Codex 从首条实际调用开始在宿主执行，指定 `sandbox_permissions="require_escalated"`。只准备输入时保留清单，跳过发送命令。
- 按[网表与文件说明](batch.md#主机准备和发送)准备 cases，保持同一工况的原生扫频。设备填写 UU 当前账号下的唯一全名或 ID。主机按首次解析的 ID 固定节点，资源名只作为本地标识。计算端存在多个 ADS 版本时可在对应资源下增加 ads_root 安装路径。示例中的设备为占位符，配置与回执留在本地。

```json
{
  "resources": {
    "nodeA": {"device": "<第一台设备的全名>", "folder": "D:\\Jobs"},
    "nodeB": {"device": "<第二台设备的全名>", "folder": "E:\\Jobs"}
  },
  "cases": [
    {"id":"forward", "netlist":"fwd.net", "files":{"dut.s2p":"data/dut.s2p"}},
    {"id":"reverse", "netlist":"rev.net", "files":{"dut.s2p":"data/dut.s2p"}}
  ]
}
```

## 从主机发起

在仓库或解压的插件根目录中，准备好上面的本机清单后执行。首次发送选新目录。

```powershell
$uu = '.\skills\keysight-ads-simulation\scripts\invoke_ads_uu.ps1'
& $uu -Plan .\work\plan.json -Run .\work\job01
```

默认等待 3600 秒，按需设置 -WaitSeconds。等待时间从分发结束开始，已发起的 UU 调用有自己的超时。若明确要求检查远端网络，在发送和接续命令都加 -CheckPeer，核查两端直连采样。非默认安装位置可用 -UUScripts 指向该版本 UU 插件的 uu-transfer/scripts 目录。

每个包只含该节点网表、声明的依赖、固定运行脚本和任务身份。远端核对包摘要，独占创建 worker 目录，按[ADS 预检流程](environment-and-compatibility.md#mandatory-preflight)先验证许可环境，再运行批处理。文件走原生后台传输，终端只处理本批次启动、状态和传输助手操作。启动器保留系统执行策略，关闭终端后计算进程的存续取决于远端 UU 和 Windows 会话环境。

## 回收与接续

- 退出码 0 表示全部回收且运行器报告成功。主机在 results/资源名/工况名 下保留 .ds、网表、日志、status.json，按[数据集验收](dataset-and-dds.md#read-and-validate-ads-datasets)核对实际信号和轴。节点预检、worker 日志及结果包在 in/批次号/资源名/result 下。
- 退出码 1 表示仍有计算进行中。主机中断或等待到期时，使用原目录执行接续命令。接续只检查状态并取回结果，保留原任务和启动次数。
- 退出码 2 时核查 uu.json 和各机日志。若 sending 或 receiving 状态的回执缺失，先核对已提交的 UU 任务、原始目标、校验和释放情况。若某节点为 prepared，表示该机尚未发送。若远端进程提前退出，核查该机 ads_批次号 文件夹内的 launch.err 和 returning 目录。仅对已确认需要重做的工况创建新批次。
- UU 105 立即停止，按 uu_message 处理。需要解锁时在被控端完成身份验证并等用户要求继续。127 在提交前等待空闲，保留已有远控。禁止自动重复发送、覆盖或重启。原始输入、回执和远端作业目录保留供核验。

```powershell
& $uu -Resume -Run .\work\job01
```
