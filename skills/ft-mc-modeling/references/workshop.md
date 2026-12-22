# 本地工作区手册

使用 Python 3.10+ 和 Pillow 10.1+。将 `$cli` 设为本 Skill 下 `scripts/workshop.py` 的绝对路径，`$w` 为工作区路径。下面用 PowerShell，其他终端相应替换变量。明确任务后可用 `python $cli doctor` 只读检查环境。需要时在自己的虚拟环境执行 `python -m pip install "Pillow>=10.1"`。视频元数据和抽帧分别使用 PATH 里的 ffprobe 和 ffmpeg。

## 确认前只读清点

```powershell
python $cli intake --target "./目标 A.obj"
python $cli intake --target "./原型" "./局部照片" --style "./作品 1" "./作品 2"
python $cli intake --target "./原工程.bbmodel" --motion "./动作一.mp4" "./动作二.mp4"
```

同一类参数支持多个文件或目录，参数本身也可重复。每条路径独立引用，带空格时仍是一条。相对路径按命令执行目录解析。无需工作区。命令只清点支持的文件，按用途和路径去重，保留不同子目录中的同名文件。它不会复制文件或写索引。

- 先看 `sources` 的分项计数与 `issues`。如果某个目录没有识别到文件，区分空目录和不支持的格式。路径失效时仅追问失效项。
- `target_models` 列出本次清点的模型候选。编号只在这一份结果内有效，选定后用完整路径保留对应关系。不要把多个模型文件自动当成多个制作项目。只有照片时也可按已确认的原型描述工作。
- `style` 可以包含多个参考库。用户已配置并选定的库可直接从工作区配置读取路径。只有在用户明确其用途后才归类，切勿把所有风格样本都加入制作队列。
- `stage=review` 一律表示待核对。是否制作由用户在对话里决定。命令行本身不会弹出确认框。

## 三维原型与样本

```powershell
python $cli inspect "./原型.gma"
$parts = @("base#frame=0,rail=0", "cover#shell=1@tag_cover")
python $cli profile "./原型.gma" --part @parts --sections 4 20 35 57 84
python $cli profile "./参考.obj" --axes=-x,y,z
python $cli profile "./样本.geo.json" --group body
python $cli study "./样本.bbmodel" --group shell handle
python $cli inspect "./载具.geo.json"
python $cli study "./载具.geo.json" --geometry-id geometry.rover --texture "./涂装.png" --group cabin wheels
python $cli layout "./载具.geo.json" --geometry-id geometry.rover --group cabin
```

- `profile` 和 `audit` 省略 `--out` 时只读并返回完整 JSON。指定 `--out` 将生成对照图与数据文件，只在确认制作后写入新目录。命令可独立于工作区运行。`profile` 只看原型，`audit` 用候选 bbmodel 对照原型，后者省略 `--ref` 只作自身检查。
- `--axes` 按长、宽、高列出原型坐标轴。第一轴从前到后递增。方块和 OBJ 默认 `z,x,y`，GMA 默认 `-x,y,z`。负号开头用等号传值。`--group` 隔离方块模型骨组及子组，排除无关的手臂和替换件。`--candidate-axes` 和 `--candidate-group` 对候选单独设置。单个原型支持未压缩方块 bbmodel、方块 geo.json、三角形或平面凸多边形 OBJ、下述 GLB 和 GMA。最多 50 万三角面。FBX 或其他不支持的网格需在可信工具里选定装配后导出三角形 OBJ，保留方向和单位。若无法读取，说明限制并确认替代依据。
- GMA 支持未压缩 GMAD 2/3 包内成套的 MDL 48、VVD 4、DX90 VTX 7 三角列表，只读静态最高精度网格。`inspect` 最多列出 256 个模型、配套文件状态、部件各版本顶点数与骨名。`--part` 先给基础模型，再给附件。用完整包内路径或唯一文件名，`#` 后只选列出的部件，编号从 0 起，省略 `#` 则各取第 0 项。`@` 后指定基础模型的刚性挂点，省略则沿用原坐标。多模型包必须选定组合。不要执行包内脚本。程序不还原运行时偏移、动画、蒙皮变形、材质或脚本控制的装配，必须看图核实。
- `geo.json` 含多个几何体时，先 `inspect`，从列出的标识中选一个。给 `profile`、`study`、`layout`、`audit --ref` 和 `publish --ref` 传入相同的 `--geometry-id`。一个几何体内可以选多个组。分体资源逐份检查，避免将所有状态或皮肤混合统计。
- `study` 在全局统计之外默认列出直接包含方块最多的八组。`--group` 按名称查看选中组及子组，指定嵌套组时归入最近的已选组。`local_groups` 中 `tilt_axes` 和 `angles` 是各方块自身转角统计，`median_thickness` 是最短边中位数。`swatches` 取自各面实际 UV，`median_contrast` 记录采样明暗极差的中位数，`median_density` 为每单位纹素数。bbmodel 只采已嵌入的 PNG。Bedrock 几何体可用 `--texture` 显式配一张 PNG，只分析带 `uv_size` 的逐面 UV，按逻辑尺寸换算实际纹素。只有盒式 UV 时改用逐面 UV 或内嵌贴图的工程。不自动搜索贴图。缺贴图时几何体只统计形体。组统计可能包含不可见面，需打开贴图复查。

### 原始 GLB 与带材质对照

`inspect` 列出当前场景参与绘制的网格节点、图元、面数、包围盒、材质和透明方式。默认选择活动场景的所有网格，可用 `--part 2 5` 选取两个节点，编号取自 `node`。检查互斥的变体，保留所需装配。原型和候选各自指定三个有符号坐标轴。对照图第一轴朝上，第二轴横向，第三轴表示深度。根据实际模型决定哪一面是正面。

```powershell
python $cli inspect ./case.glb
python $cli profile ./case.glb --axes y,x,z --out ./study
python $cli audit ./case.bbmodel --ref ./case.glb --axes y,x,z --candidate-axes y,x,z --detail 25 65 --out ./compare
python $cli -w $w publish case ./case.bbmodel --ref ./case.glb --axes y,x,z --candidate-axes y,x,z --detail 25 65 --features ./features.json --note "核对双面装配与提手开口"
```

带 `--out` 的 GLB 分析及候选目录中，打开 `surfaces.png` 查看两侧、厚度和斜视。候选与原模按各自主轴等长、同视角比较。图像为基础色与近似光照，只合成最近的一层半透明表面。用 `layout` 单独复查实际尺寸和握点。不可把投影重合率当作整件还原度。

GLB 出稿前，助手把实际核对结果写入草稿中的 UTF-8 JSON 文件。以下为独立示例。每个主要结构应单列，注明数量与位置、对应的真实组名、处理方法和省略原因。覆盖 front、back、profile，可另加 oblique。工具验证组名与记录完整性，将记录存入 `geometry.json`。其他格式可选用同一参数。无需用户手填。

有抛壳窗时，在 `--features` 清单中单列“抛壳窗”，填写窗框和内件对应的实际组名，在 `decision` 写明核对姿态、两端和下角的贴合结果。未使用清单时写入制作记录。工具只校验记录格式和组名，出稿前仍需完成[抛壳窗闭合检查](modeling.md#抛壳窗闭合检查)。

```json
[
  {"view":"front","feature":"箱盖左右两个锁扣","groups":["latches"],"decision":"两个扣体有凸起，细划线画进贴图"},
  {"view":"back","feature":"箱背两只提手","groups":["handle_l","handle_r"],"decision":"分别保留两端固定点和中间净空"},
  {"view":"profile","feature":"盖沿向外翻折","groups":["lid"],"decision":"用长斜面包边，侧看不穿过锁扣"}
]
```

适用范围为单个内嵌 BIN 的 GLB 2.0，最大 256 MiB，普通三角图元、浮点位置、内嵌 PNG 或 JPEG 基础色贴图。刚性网格应用父子节点变换。蒙皮网格按绑定空间静态读取，需复核各部件共用坐标系。遇到混合空间、变形、扩展、压缩或外置贴图，可分组选取或先用可信编辑器烘焙指定装配。工具不解析外部 URI，不重现着色器、采样器、顶点色、骨骼运动及完整透明排序。若需转换，保留原始材质视图用于核对，注明缺失依据。

`audit` 的 `contacts` 统计静态可见方块经组变换后的接触关系，容差为 0.00001 个模型单位。单独检查小组件是有意分离还是悬空。相交也算接触，连通不能证明无穿插或表面无缝。零厚度面或超过 5000 块时改用分组复核。

## 核对原坐标

`layout` 不播放动画，按 Blockbench 的 XYZ 返回可见方块范围、尺寸和经过父组变换的枢轴。默认报告顶层组的枢轴，`--group` 可指定部件。支持 bbmodel 和 Bedrock 方块几何体，后者先转换到编辑器坐标。预览手臂、备用状态、仅用于定位的方块会影响读数，先隔离主体。

确认制作后，可给 `--out` 指定尚不存在的 PNG 文件，父目录应已建立。省略它只读取数据。对照工程可独立指定 `--sample-id` 和 `--sample-group`。

```powershell
python $cli layout "./草稿.bbmodel" --group body --sample "./上版.bbmodel" --sample-group body --out "./位置.png"
python $cli layout "./草稿.bbmodel" --sample "./载具.geo.json" --sample-id geometry.rover --out "./整车位置.png"
```

青色为待查件，橙色为参照，深蓝为重叠，黄点为原点。两者使用相同的原点、倍率和网格。侧视 Y 向上，俯视 X 向上，Z 均向右。图上不读取透明度和游戏内变换。先核实两份工程的坐标约定，再判断偏差。常规 `profile` 与 `audit` 的归一化轮廓图无法替代这一步。独立位置图保存在项目中，需单独链接，不在自动验收归档范围内。

## 确认后管理素材

```powershell
python $cli -w $w init --ref "./已有素材库"
python $cli -w $w scan
python $cli inspect "./目标.obj"
python $cli study "./样本一.bbmodel" "./样本二.bbmodel"
python $cli frames "./参考.mp4" "./抽帧一" 0.2 0.45 0.78
```

`init` 只运行一次。`--ref` 可省略或重复，按调用时目录解析并保存绝对路径。以后编辑 `workspace.json` 的 `references` 数组添加外部库，配置内的相对路径按工作区根解析。默认 `素材库` 可放子文件夹。`scan` 只更新本地 `index.json`，跳过隐藏目录、子目录联接和符号链接。`study` 只读取选定的 bbmodel、geo.json 和显式配对的 PNG，异常样本会有 notes 或 skipped。`frames` 只接受本地 MP4、MOV、MKV 和新目录，每次最多 48 个时间点。大文件可保留在原处。同一目标引用不同目录中的同名文件时，在制作记录里按原路径区分，避免把同名文件平铺复制进输入目录。

## 块数预算

按用户要求给项目设定目标与硬上限。可在 `new` 时带上 `--target-cubes` 和 `--max-cubes`，也可以在已有项目用 `budget` 设置。下面是独立示例，数值不作为全局默认。

```powershell
python $cli -w $w budget "道具 01" --target-cubes 500 --max-cubes 800
python $cli -w $w budget "道具 01"
python $cli -w $w audit "./草稿一.bbmodel" --project "道具 01" --ref "./目标.obj" --out "./用量复查"
```

- 数值保存到 `project.json`。`budget` 省略两个选项时只读，只设其中一个会保留另一个。`status` 显示当前预算。没有约定就保持未设，结合风格样本做内部估算。修改用户确认的上限需用户同意。
- `audit --project` 可查看超限草稿。`publish` 自动按项目配置校验，超出目标会提示，超过硬上限则不生成版本。所有方块均计数，包括隐藏和未导出的方块，摄像机不计。局部对照的 `--candidate-group` 不缩小计数范围。旧项目未设预算也可照常使用。
- `geometry.json` 中的 `complexity.parts` 按部件统计互不重复的用量，高占比的外层容器会展开。`study` 也返回前八项 `major_parts`。`bevel_45` 统计分组内任一局部轴约为 45°（模 90°）的方块数。检查报告提示同截面密集旋转、方向过多或导轨未见斜面。提示基于局部转角、尺寸和组名，可能漏掉父组旋转或非标准命名，也可能把合理的细节列出。需要实际看图判定。

## 确认后的造型复查

```powershell
python $cli profile "./原型.gma" --part @parts --detail 0 12 --detail 60 100 --out "./原型检查"
python $cli audit "./草稿一.bbmodel" --ref "./原型.gma" --part @parts --detail 0 12 --detail 60 100 --out "./复查一"
python $cli audit "./草稿二.bbmodel" --ref "./目标.obj" --sections 4 25 55 61 80 95 --detail 50 75 --angle 155 15 --out "./复查二"
```

- `geometry.png` 和 `geometry.json` 对照侧顶投影与截面。两者分别按各自全长归一为 100，横向和高度按各自包围盒居中。`size` 保留原单位长宽高，截面数值均按全长百分比。`--sections` 可指定 1 至 24 个大于 0 小于 100 的截面，默认 10 个。青色为原型，橙色为候选，投影灰色为重合区域。截面显示内部边线。
- `--detail 起点 终点` 可重复至六次，按归一全长 0 到 100 裁切生成同角度、同倍率的 `details.png`。`--angle 水平角 俯角` 单位为度。裁切面保持开放，切口处看见的内部结构要与整件对照。局部白模不读取纹理或透明度。
- 宽高相对变化超过 12%、截面形状差异 `FORM` 大于 0.08、投影交并比小于 90% 会提醒复核。形状差异是把两个截面各自缩放到单位框后，比较横纵各 20 条线上外缘跨度的平均绝对差。小于 10 像素的封闭空区忽略，其余按纵向交叠和中心位置近似匹配。已匹配的原型开口面积至少为 0.5 平方归一单位、候选面积相对它变化达到 ±25% 时，`views` 下的 `changed_openings` 记录原型范围、两份投影面积和变化百分比。逐项分辨形状改变、遮挡或开口合并，阈值只作提示。侧顶投影无法量出端面错台，可按[斜肩检查示例](modeling.md#检查斜肩的两个端面)单独测量。有原型时，`views` 下的 `open_notches` 单列与外界连通的窄缺口。按全长归一，默认关注宽度约 1.25% 以内、深度至少约 0.6%、两侧边界有突变的凹口，邻近原型也有相似凹口时忽略。侧顶投影不保证找全所有缺口，设计凹槽也可能被标出。存在外缘窄缺口或未匹配的小开口时，`geometry.png` 底部按候选投影放大标出最多八处，邻近开口合并展示，优先保留深窄的外缘缺口，再按面积保留较大的小开口。详见 `views`，`center` 按图像向下为正。大面统计取边长至少 3 纹素、面积至少 64 纹素的完全不透明 UV。材质统计覆盖候选整体，不随几何选组裁切。数据是检查线索，始终由人验收。

## 版本

```powershell
python $cli -w $w status
python $cli -w $w new "道具 01" --brief "第一人称模型" --input "./目标.obj"
python $cli -w $w status "道具 01"
python $cli -w $w publish "道具 01" "./草稿一.bbmodel" --ref "./目标.obj" --detail 65 100 --note "补齐背面与握把"
python $cli -w $w accept "道具 01" --version 1
```

`--input` 可重复，复制到 `制作项目/<名称>/输入`。脚本和工作副本放在同项目的 `草稿`，简报在 `project.json`，人工判断写入 `制作记录.md`。`publish` 要求可读的未压缩方块工程，已有贴图需内嵌 PNG。复制原字节，生成 `输出/v001`、四视图、几何复查图与报告。支持上述 `audit` 的同组比对参数，指定局部范围时同时归档局部图。可用 `--clip 动画名` 增加 GIF。版本号递增。`accept` 仅用于明确验收，核对报告中的文件摘要，复制到 `已验收/<名称>/v001`，不覆盖旧档。修改候选后需要重新出稿。

## 独立预览

```powershell
python $cli render "./草稿一.bbmodel" "./四视图.png"
python $cli render "./草稿一.bbmodel" "./动作.gif" --clip inspect --view side --start 0.2 --end 0.8 --fps 24
python $cli -w $w demo
```

预览只写新文件。动作可用完整名或唯一末段，视角 `hero side front rear top`，每次最多 360 帧。`demo` 生成独立的 Kite-03 原创扫描器和 survey 动画。数字分组轨支持线性、阶跃和近似贝塞尔。正交预览按首帧取景，远距离移动可能出画。特殊插值、多值关键帧、表达式、网格、相机、约束和游戏渲染请用原工具复核。`inspect` 读取标准 JSON、OBJ 顶点范围、图片尺寸和视频元数据。GLB 另列网格节点与材质摘要。FBX 仅登记。脚本不执行外部模型携带的指令。
