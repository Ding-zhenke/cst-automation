# 登记可复用图组

已有可信的分件场景、相机和图版时，在项目本地建立 `viewsets/<图组>/`。同一版本可按用途登记多个图组，目录名包含版本与图意。源项目继续保存原件，图组内使用核对过的副本。仓库中的实例放在忽略的 work 目录，发布技能只带通用脚本和说明。

每个任务对应一份 .blend、一个[静态视图方案](views.md)和上次重开确认的网格数。保留原相机用空对象 `{}` 作方案。素材用目录内相对路径，材质库相对方案文件放置。示例 views.json 如下。

```json
{
  "jobs": [
    {"id":"overview","scene":"assembly.blend","plan":"overview.json","meshes":3},
    {"id":"detail","scene":"assembly.blend","plan":"detail.json","meshes":3}
  ]
}
```

若需要沿用标注和排版，顶层另加 `"outputs":["plate.png"],"assets":["anchors.json"]`。人工核对来源可信的 compose.py，脚本从唯一参数取得输出目录，从其下的任务 ID 子目录读取 PNG，在输出目录根写入列出的 PNG。按需另存 SVG。把所需字体文件、辅助脚本、标注数据等本地依赖列入 assets。图组使用自包含场景，外链纹理等先打包进 .blend。

用装有 Pillow 和图版依赖的项目 Python 登记。仓库使用 .venv，$s 指向 skills。锁定操作只记录摘要，场景和图版仍须来自已核验版本。

```powershell
& "$s\keysight-ads-simulation\scripts\invoke_hidden.ps1" -Executable $py -ArgumentList @(
  '-B',"$s\cst-blender\scripts\viewset.py",$folder,'--lock')
exit $LASTEXITCODE
```

首次出图和后续重绘都用[技能入口](../SKILL.md)的命令。按要求选本版或上版，先核对目标版本。数据、场景或图版变动时在新目录更新并重新登记。脚本逐个后台调用 Blender，复查重开、网格数、预期视图及尺寸、空图和输入摘要。report.json 记录各图像素摘要。普通回合只查目标小图，复测可在本机对照同尺寸的 RGBA 摘要，仅在有差异时检查细节。
