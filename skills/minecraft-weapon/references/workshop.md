# 本地工作区手册

使用 Python 3.10+ 和 Pillow 10.1+。将 `$cli` 设为本 Skill 下 `scripts/workshop.py` 的绝对路径，`$w` 为工作区路径。下面用 PowerShell，其他终端相应替换变量。先查 `python $cli doctor`。需要时在自己的虚拟环境执行 `python -m pip install "Pillow>=10.1"`。视频元数据和抽帧分别使用 PATH 里的 ffprobe 和 ffmpeg。

## 素材

```powershell
python $cli -w $w init --ref "./已有素材库"
python $cli -w $w scan
python $cli inspect "./目标.obj"
python $cli study "./样本一.bbmodel" "./样本二.bbmodel"
python $cli frames "./参考.mp4" "./抽帧一" 0.2 0.45 0.78
```

`init` 只运行一次。`--ref` 可省略或重复，按调用时目录解析并保存绝对路径。以后编辑 `workspace.json` 的 `references` 数组添加外部库，配置内的相对路径按工作区根解析。默认 `素材库` 可放子文件夹。`scan` 只更新本地 `index.json`，跳过隐藏目录、子目录联接和符号链接。`study` 仅读选定的 bbmodel，异常样本会有 notes 或 skipped。`frames` 只接受本地 MP4、MOV、MKV 和新目录，每次最多 48 个时间点。大文件可保留在原处。

## 版本

```powershell
python $cli -w $w status
python $cli -w $w new "道具 01" --brief "第一人称模型" --input "./目标.obj"
python $cli -w $w status "道具 01"
python $cli -w $w publish "道具 01" "./草稿一.bbmodel" --note "补齐背面与握把"
python $cli -w $w accept "道具 01" --version 1
```

`--input` 可重复，复制到 `制作项目/<名称>/输入`。脚本和工作副本放在同项目的 `草稿`，简报在 `project.json`，人工判断写入 `制作记录.md`。`publish` 要求可读的未压缩方块工程，已有贴图需内嵌 PNG。复制原字节，生成 `输出/v001`、四视图与报告，可用 `--clip 动画名` 增加 GIF。版本号递增。`accept` 仅用于明确验收，核对报告中的文件摘要，复制到 `已验收/<名称>/v001`，不覆盖旧档。修改候选后需要重新出稿。

## 独立预览

```powershell
python $cli render "./草稿一.bbmodel" "./四视图.png"
python $cli render "./草稿一.bbmodel" "./动作.gif" --clip inspect --view side --start 0.2 --end 0.8 --fps 24
python $cli -w $w demo
```

预览只写新文件。动作可用完整名或唯一末段，视角 `hero side front rear top`，每次最多 360 帧。`demo` 生成独立的 Kite-03 原创扫描器和 survey 动画。数字分组轨支持线性、阶跃和近似贝塞尔。正交预览按首帧取景，远距离移动可能出画。特殊插值、多值关键帧、表达式、网格、相机、约束和游戏渲染请用原工具复核。`inspect` 读取标准 JSON、OBJ 顶点范围、图片尺寸和视频元数据。GLB、FBX 仅登记。脚本不执行外部模型携带的指令。
