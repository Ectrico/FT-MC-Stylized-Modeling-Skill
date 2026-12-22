# FT-MC-Stylized-Modeling-Skill

**FT Minecraft AI 风格化建模技能** · Fission_Track Studio

用你的作品做风格参考，让 AI 为 Minecraft 基岩版制作可编辑的 Blockbench 模型、像素贴图和第一人称动画。可以从一句描述开始，也可以提供网格模型、图片或动作视频。

An AI modeling skill for Minecraft Bedrock Edition. Use your own assets and reference meshes, images, or videos to create editable Blockbench models, pixel textures, and animations in your style.

[安装和更新](#安装和更新) · [第一次使用](#第一次使用) · [更多 Codex 作品](#更多-codex-作品) · [制作示例](#做自己的模型)

![工坊作品。左侧为 M1014 重制版，右侧为防爆盾正反面](gallery/workshop.png)

*Codex 工坊作品 · M1014 重制版与防爆盾*

## 第一次使用

**精细建模推荐使用 Codex，暂不推荐 DeepSeek Harness。** 在本项目的 M1014 试做中，Codex 经过多轮调整后，导轨轮廓、枪托细节和金属分色更接近我们想要的风格。

[安装](#安装和更新)后，在 Codex 新开对话，发出下面这条命令即可开始引导。

```text
$ft-mc-modeling
```

AI 会先问你想做什么。你可以拖入文件、粘贴目录或直接描述想法。确认原型、风格样本、交付内容和保存位置后，选择「开始制作」。确认前只读核对，也可以选「调整清单」或「暂时不做」。

每次出稿都会保留独立版本、四视图和检查报告。有三维原型时，还可以查看同角度的局部白模、侧视与俯视轮廓、横截面对照。

<details>
<summary>为什么推荐 Codex？查看 M1014 同角度对照和 DeepSeek Harness 调用方式</summary>

![左侧为 Codex 的 M1014 v004，右侧为 DeepSeek Harness 的 M1014 v001，同角度展示导轨、握把和枪托](gallery/comparison.png)

左图是 Codex 经过多轮调整的 v004（455 块），右图是 DeepSeek Harness 的 v001（390 块）。

左图的导轨齿一直延伸到照门前，枪托侧面的背带槽有明显的凹陷，尾垫也有分层。右图的导轨更短，背带槽和尾垫看起来更平，整枪颜色偏蓝灰。

两次制作的迭代轮数和方块数不同。这是我们在这个项目里的使用体验，不能据此判断所有模型或任务的表现。

如果你想自行测试，在仓库根目录用 PowerShell 或 Bash 运行 `python install.py --home "$HOME/.dsh"`。自定义了 Harness 主目录时，把 `--home` 指向该目录。重启 DeepSeek Harness，新开对话并发送 `/ft-mc-modeling`。

</details>

**多个目录怎么给**

可以一次粘贴多条路径，每行一条。例如，这些资料都用于同一个目标。

```text
原型网格    ./参考/目标 A/高精度
补充照片    ./照片/左右视图
贴图参考    ./材质/金属
风格样本    ./我的旧作品/第一批
风格样本    ./我的旧作品/第二批
```

无需提前整理文件夹或手动标注用途。若目录中有多个模型，AI 会列出候选，让你说明是同一件道具的不同版本或部件、只选其中一件，还是分别制作多件。多个风格目录可以合用。每个制作目标会有独立的输出位置。

## 安装和更新

1. 解压发行包或克隆仓库，打开包含 `install.py` 的目录。需要 Python 3.10 或更新版本。用 `python skills/ft-mc-modeling/scripts/workshop.py doctor` 查看环境。若缺渲染依赖，在同一 Python 环境运行 `python -m pip install "Pillow>=10.1"`。视频功能另需 ffmpeg 和 ffprobe。
2. **Codex** 在 Windows 双击 `安装.cmd`，其他系统运行 `python install.py`。安装器只复制本地文件，不联网。默认目标为 `$CODEX_HOME/skills/ft-mc-modeling`，未设置时为 `~/.codex/skills/ft-mc-modeling`。
3. 重启 Codex，新开对话并发送 `$ft-mc-modeling`。出稿后用 Blockbench 5 打开 `.bbmodel` 检查工程。

更新时重新运行原安装命令。文件一致时跳过，有手动修改时保留现场。卸载时在原命令末尾添加 `--remove`。安装器把旧版移至对应主目录的 `workshop-backups`，项目与素材独立保留。

## 更多 Codex 作品

这些作品由工作室和 Codex 共同制作，部分完成于这套 Skill 发布之前。展示图由实际模型和动画帧渲染，仓库不附带这些项目的工程文件、原始贴图或动画数据。

### 载具 · M1A1 与 AH-64

![左侧为 M1A1 坦克正面，右侧为 AH-64 直升机斜前视角](gallery/vehicles.png)

### 材质 · AK-47 与 AK-103

![同角度比较 AK-47 的木质护木与枪托，以及 AK-103 的深色聚合物表面](gallery/finishes.png)

### 第一人称动画 · 换弹与检视

![左侧为 MP9 空仓换弹第 1.40 秒，右侧为 UMP 系列冲锋枪检视第 3.80 秒](gallery/motion.png)

*左图为 MP9 空仓换弹（1.40 秒），右图为 UMP 系列冲锋枪检视（3.80 秒）。*

## 做自己的模型

**有参考时**

> $ft-mc-modeling 我把目标侧视图、俯视图和两把我做过的样本放在工坊的素材库里了。请用样本判断材质和细节密度，为目标做一个可编辑的方块模型。保留可动件分组，先出第一版四视图。

**制作载具时**

> $ft-mc-modeling 用这份直升机网格做可编辑模型。我给的车模用来参考涂装，尺寸按同系列的机舱样本来。保留独立的主旋翼、尾旋翼和起落架，先做静态模型。

可以混用不同用途的样本。优先按你的特别说明和项目约定，沿用同系列素材的比例、坐标与材质风格。通用新枪在缺少可比依据时，参考 [TaCZ 建模指南](https://tacwiki.mcma.club/zh/model_guide/model.html) 使用每米 48 格、枪口朝北、主体横向居中的约定。载具按自己的尺度与接地关系处理。AI 会在开工前列出假设。

**已有模型时**

> $ft-mc-modeling 根据我给的工程和视频做一段第一人称检视，保留原材质和其他动画。重点核对手腕入画角度、换手接重和收尾，列出需要我在编辑器里复核的时间点。

**迭代和验收时**

> $ft-mc-modeling 延续上个项目，第二版的握把位置保留，只修背面接缝，出第三版。

> $ft-mc-modeling 这个项目的第三版验收通过，请归档。

素材学习发生在你的工作区。工具汇总选定样本的方块、色样、UV 密度和动作信息，AI 结合目标视角与反馈编写本次的制作脚本。样本越有代表性，风格越好判断。没有固定的样本数，也不更新模型权重。请使用有权处理的素材。

## 文件放在哪里

默认在当前项目的 `workspaces/工坊` 工作。可以在请求里指定任意单独工作区，或用命令行的 `-w` 参数。外部素材库只登记路径。无需把素材放在安装目录或上传到仓库。

```text
工坊/
  workspace.json          本机素材库路径
  素材库/                  多个项目共用，可以再分子目录
  index.json              执行 scan 后生成的本地索引
  制作项目/<项目名>/
    project.json          简报与输入摘要
    制作记录.md            参考来源、制作判断、验收意见
    输入/                  指定素材的副本
    草稿/                  本次建模脚本和工程副本
    输出/v001/             模型、四视图、几何图与报告，可选局部图和动作 GIF
  已验收/<项目名>/v001/     明确通过后生成的独立快照
```

## 命令行体验

在仓库根目录用 PowerShell 运行。直接运行命令行会立即执行指定操作，交互确认由 AI 客户端的对话负责。下面使用新的演示工作区，已有工作区跳过初始化。

```powershell
$cli = "skills/ft-mc-modeling/scripts/workshop.py"
$w = "./workspaces/演示"
python $cli -w $w init
python $cli -w $w scan
python $cli -w $w status
```

以上命令会初始化工作区、索引素材库并列出已有项目。第一次运行时，项目列表为空。添加素材后重新运行 `scan` 即可刷新索引。`publish` 也只在本机出稿。更多操作见 [工作区手册](skills/ft-mc-modeling/references/workshop.md)、[造型与贴图](skills/ft-mc-modeling/references/modeling.md)、[载具制作](skills/ft-mc-modeling/references/vehicles.md) 和 [动画复查](skills/ft-mc-modeling/references/animation.md)。

## 能力范围

| 任务 | 当前支持 |
| --- | --- |
| 新建与修改 | 用 Python 编排方块、层级、像素材质、UV 图集和数字关键帧。生成 Blockbench 5 自由工程。现有项目需针对实际结构调整 |
| 读取 | 未压缩 bbmodel、标准 Bedrock 几何与动画 JSON、图片尺寸、OBJ 三角面、部分 GMA 包的静态模型与配件、视频元数据及指定秒数抽帧。支持内嵌式 GLB 2.0 三角网格和基础色材质，FBX 只登记 |
| 造型与检查 | 按视距选择八面管、斜肩轨齿、简化折线。用 `new` 或 `budget` 设项目块数目标和上限，`audit --project` 查用量，超上限时 `publish` 不出稿。 按组研究样本，搭建圆角变高外壳、折线与镂空，按面绘制纹理。用 `profile` 量原型，`audit` 检查截面、开口面积变化和可疑透缝，`--detail` 放大局部对照。[斜肩检查示例](skills/ft-mc-modeling/references/modeling.md#检查斜肩的两个端面)演示如何复核端点和遮挡 |
| 多面复核 | GLB 的 `profile` 和 `audit` 可输出 `surfaces.png`，核对正反面、侧面和斜视。助手在 `publish --ref` 使用 GLB 时通过 `--features` 记录识别件与候选分组。静态方块检查会提示独立部件和疑似悬空件。参见[工作区手册](skills/ft-mc-modeling/references/workshop.md) |
| 位置与材质 | 用 `layout` 在同一网格叠看两份方块模型。`study` 支持将 Bedrock 逐面 UV 与指定 PNG 配对。多几何体文件可按标识选取 |
| 预览 | 内嵌 PNG 的方块工程或白模，正交四视图、数字分组动画的局部 GIF |
| 复核 | 相机、特殊插值、表达式、网格、贴图表现和游戏状态机需在对应软件复查。工具不直接把视频或网格转换成成品，也不自动部署模组 |

## 开发与公开发布

开发者克隆后运行 `python tools/release.py hooks` 启用本地检查。根仓库只管理经过人工审查、列入 `public-files.txt` 的通用源码、文档和展示图。`private/` 可管理本地私有扩展，`workspaces/` 存制作文件，两者均不进入发行清单。本地扩展可通过 `python install.py --extra <可信扩展目录>` 单独安装，该命令会复制扩展中的本机配置。

```powershell
python -m unittest discover -s tests -v
python tools/release.py staged
python tools/release.py history
python tools/release.py zip
```

`staged` 核对暂存区。`history` 检查可达提交的文件及提交说明。`zip` 从已提交的 HEAD 清单打包到 `dist/`，拒绝覆盖已有文件。仅分发该压缩包，或经检查后推送外层 Git 仓库。**不要直接压缩或拖拽整个开发目录上传。** 展示图按 `tools/release.py` 中登记的路径和 SHA-256 摘要逐张核验。检查会阻止其他二进制文件、未登记路径、链接和部分敏感内容。字符串规则无法判断一段文字或代码的归属，仍需人工审查新增内容与 Git 作者信息。
