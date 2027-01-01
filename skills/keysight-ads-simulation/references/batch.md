# ADS 多机批量计算

希望由本机启动远端 ADS 并取回结果时使用 [UU 单命令流程](uu-batch.md)。以下介绍共享目录方式。

将相互独立的网表分给多台已有 ADS、模型库和许可证的机器。每个资源用一个约定的读写共享目录，主机和计算端可以用不同路径访问同一目录。共享目录需要支持原子创建目录和同目录重命名。只用获准的受信目录、机器和已审阅的网表。计算端由操作者显式启动一次，处理指定批次后退出。没有常驻服务或自动发现。

单次很快的任务先用一小批测量总耗时。一个资源只启动一次 ADS Python，批内每个网表调用一次仿真器。保留网表中的原生扫频。把独立参数组合或激励方向分给各节点。每个资源收一个压缩包，批内相同内容和扩展名的输入只存一份。每台机器完成整批后发布一个结果包。

## 主机准备和发送

在仓库根目录运行。使用插件时将 `$scripts` 指向插件的同名目录，`$tool` 指向其中的 `ads_batch.py`，`$py` 选普通 Python 3.9+。准备 `work/plan.json`，路径相对清单。先建好共享目录。

```json
{
  "resources": {"nodeA": "//host-a/ads", "nodeB": "//host-b/ads"},
  "cases": [
    {"id": "forward", "netlist": "forward.net", "resource": "nodeA",
     "files": {"dut.s2p": "data/dut.s2p"}, "block": "HB1.HB"},
    {"id": "reverse", "netlist": "reverse.net",
     "files": {"dut.s2p": "data/dut.s2p"}, "block": "HB1.HB"}
  ]
}
```

资源和工况名用英文字母开头，后接字母、数字或下划线，最长 48 字符，忽略大小写后唯一。保留 Windows 设备名和 `inputs`。省略 `resource` 时按清单顺序分给当前工况数最少的资源，同数时优先靠前者。

使用 UTF-8 网表。`files` 的键逐字匹配网表中双引号内的路径，例如 `File="dut.s2p"`，值指定主机上的实际文件。发送时把这些引用改为相对于仿真工作目录的 `../inputs/<SHA256>.s2p`，原文件保持原样。支持单文件数据和模型。逐项核对路径、许可、端口和频率。程序检查常见的双引号 File 和 #include，表达式、嵌套引用、模型库和 PDK 需另行核对，保证每台机器可用。避免使用指向原工程的绝对输出路径。来自 CST 的网络先做[场路交接检查](../../../docs/guides/cosimulation_handoff.md)。

```powershell
$scripts = (Resolve-Path 'skills/keysight-ads-simulation/scripts').Path
$tool = (Resolve-Path 'cst_automation/ads_batch.py').Path
$py = (Resolve-Path '.venv/Scripts/python.exe').Path
& "$scripts/invoke_hidden.ps1" -Executable $py -ArgumentList @($tool,'dispatch','work/plan.json','work/batch01')
```

检查返回的 batch、各资源的工况、bytes、sha256 和 state。主机新目录 `work/batch01` 保留 `batch.json` 和请求包。分发中断后以 `publish work/batch01` 补发原包。已存在包须摘要一致。只把本节点对应的批次号、资源名和主机记录的请求摘要交给计算端。共享目录中的回执用于校验传输完整性，访问权限由主机安全设置管理。

## 计算端运行

每台计算机上使用同一版本的脚本。按[环境预检](environment-and-compatibility.md#mandatory-preflight)确认宿主、版本、许可和本次求解授权。Codex 原生首条命令在许可宿主使用 `sandbox_permissions="require_escalated"`。在计算端设置该机的 `$scripts`、`$adsRoot` 和主机给出的 `$batch`、`$sha256`。示例中 nodeA 的本地共享目录是 `D:\Exchange`，独立计算目录选短的 ASCII 路径。

```powershell
& "$scripts/invoke_ads_python.ps1" -AdsRoot $adsRoot -Script "$scripts/ads_preflight.py"
if ($LASTEXITCODE -ne 0) { throw 'ADS preflight failed' }
$opts = @('--queue','D:\Exchange','--resource','nodeA','--batch',$batch,'--sha256',$sha256,'--scratch','D:\A')
& "$scripts/invoke_ads_python.ps1" -AdsRoot $adsRoot -Script "$scripts/run_ads_batch.py" -ScriptArgs $opts
```

每个节点原子创建 `claimed` 后开始求解。单个工况报错时保留失败信息，继续处理同批其余工况。返回码 2 表示存在失败工况，仍需回收。结果包写入本地且生成 `complete.json` 后，回传失败可用原参数重试，只重发原结果。已有领取记录且本地未完成时，核查原进程和日志，避免重复求解。

## 回收

```powershell
& "$scripts/invoke_hidden.ps1" -Executable $py -ArgumentList @($tool,'collect','work/batch01','--wait','600')
```

默认检查一次。可反复回收，已完成的资源先落盘。退出码 0 表示全部回收且运行器报告成功，1 表示尚有 pending 或 claimed，2 表示有失败工况或传输校验异常。按 `results/<资源>/<工况>/` 找到本地网表、仿真器输入、日志、`.ds` 和 `status.json`，失败工况保留实际生成的文件。原始状态中的路径指向计算端，主机按回收目录定位。保持原始回收目录只读，把派生数据写在别处。收取后按[数据集验收](dataset-and-dds.md#read-and-validate-ads-datasets)核对具体信号、完整轴和数值。

## v1 文件格式

共享根下的 `<batch>/<resource>/request` 与 `result` 各有 `packet.zip` 和含 sha256 的 `receipt.json`。请求包含 `request.json`（version、batch、resource、cases）、各工况网表及 inputs。回传包含 `result.json`（version、batch、resource、request_sha256、各工况秒数 seconds）和工况文件。主机匹配原始请求摘要、批次、节点及完整工况集合，按文件白名单解包并记录本地校验值。
