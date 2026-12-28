# 从一份课件到可带走的复习包

## 学生只需要提供什么

把老师的课件、通知、个人笔记放在同一个本地文件夹。给 Agent 这个文件夹的位置，以及你知道的考试要求。看 [可复制的委托语](PROMPTS.md)。没有题型通知也能开始。先想试一下效果时，下载项目后打开 [离线示例](../example/Start.html)。

## 给 Agent 的运行步骤

下面所有命令都从仓库根目录执行。Python 3.10 或更高。选一个安装有中文字体的环境。Linux 建议准备 Noto Sans CJK SC。示例用相邻的 `input`、`work` 和 `out` 三个目录。路径有空格时加双引号。不要把私有资料放进公开仓库。

### 1　准备隔离环境

Windows PowerShell 无需修改脚本执行策略。

```powershell
py -3 -m venv .venv
$env:Path = (Resolve-Path ".venv/Scripts").Path + ";" + $env:Path
python -m pip install -r requirements.txt
python -m studio doctor
```

macOS 或 Linux 可用以下命令。

```bash
python3 -m venv .venv
. .venv/bin/activate
python -m pip install -r requirements.txt
python -m studio doctor
```

基础依赖足以导入常用文件、导出两本 Word 及无声动画网页。视频、声音与浏览器验收另装媒体依赖。若没有可用的本地 Chrome、Edge 或 Chromium，再用 Playwright 安装 Chromium。

```bash
python -m pip install -r media.txt
python -m playwright install chromium
```

安装依赖可能需要联网。课程编排和渲染命令本身无需 API 密钥、外部模型或远程存储。`doctor` 展示模块能否导入，浏览器、字体及系统语音仍需实测。浏览器路径也可由 `--browser` 指定。

### 2　先跑通虚构示例

```bash
python -m studio check example --source example/inputs
python -m studio build example --out ../demo-out
python -m studio verify ../demo-out
```

想试成片时另用一个空目录。

```bash
python -m studio build example --out ../demo-films --video --chapters 1 --width 960 --fps 24
python -m studio verify ../demo-films --deep
```

[示例原始材料](../example/inputs) 提供三章和一份考试说明。[课程数据](../example/course.json) 已经写好，直接构建即可。想练习接手一门新课时，用这四份材料重新 ingest，观察草案与成稿的区别。

### 3　给真实课程建立工作区

```bash
python -m studio ingest ../input --out ../work --title "我的课程"
```

本次考试完整题型已有明确依据时，可在上面一条命令末尾加 `--exam "简答题,论述题"`。这会把学生的明确说明写入 S00，并将允许类型限制为这份列表。只知道部分题型时保留原话及不确定性，由 Agent 编辑 exam。

| 输入 | 处理方式 | 要留心的地方 |
|---|---|---|
| PPTX | 按页提取文本框、组合形状、表格和讲者备注 | 图示、连线、动画顺序需看原页 |
| PDF | 一页一个定位，保留文件页序 | 多栏顺序、扫描件、下标和公式需核对 |
| DOCX | 按正文段落与表格顺序定位 | 不把正文块编号当作打印页数 |
| TXT、Markdown | 保留行号，按空段或标题分块 | UTF-8 优先，GB18030 回退 |
| 图片与低文字量扫描页 | 默认标出待核实，可选 OCR | 页眉有字也可能遮住下方图片内容 |
| 旧版 .ppt、.doc 和特殊格式 | 在未纳入清单标出 | 用本地可信软件另存 PPTX、DOCX 或 PDF，再从新目录导入 |

图片与稀疏 PDF 页可使用本机 Tesseract。准备可执行文件、中文与英语语言包，再执行 `python -m pip install pypdfium2 Pillow`，导入时加 `--ocr chi_sim+eng`。有些图文混排页有足够文本，不会自动触发 OCR。即使 OCR 返回了文字也要校对。没有 OCR 时，可由获准看图的 Agent 直接核实原图，在 checked 写明依据。

### 4　整理和核对

打开 work 下的 intake.md、evidence.json、course.json。前两份是索引，最后一份是候选分章草案。按 [Agent 总流程](../AGENTS.md) 与 [数据格式](FORMAT.md) 编写课程。空白草案无法发布，保留此检查能防止把原始 OCR 和题型猜测当成成品。

- 先按教师口径重排章节，确定哪些材料应当引用、留作补充或排除。
- 逐章编辑要点、回忆题、答案和画面，按本次考试要求出题。
- 核图和复核数据，填入 checked。问题未解决时写进 issues，不能把缺失处编成结论。
- 运行下列命令，修改检查器具体指出的项目，再读原件确认语义。

```bash
python -m studio check ../work --source ../input
```

### 试作一个样章

只写完第一章时，运行 `python -m studio build ../work --out ../sample --proof 1`。需要试片可加 `--video`。已经写入的题目仍须符合允许类型，其他章和全课证据覆盖暂不检查。样章在独立目录内从 01 编号，课程名保留原章序号。不要为预览把未完成的资料假装标为已排除。正式导出须去掉 `--proof`。

### 5　正式导出

如果只要两本 Word，可省去每个点的 caption、visual、voice，直接运行 `python -m studio books ../work --source ../input --out ../books`。这条命令只检查文稿和证据。需要完整动画时，仍须填写镜头字段并执行下列构建。

```bash
python -m studio build ../work --source ../input --out ../out --video --author "你的署名"
python -m studio verify ../out --deep
```

已有本地音乐或录音时，在 build 命令加上 `--music "../sound/music.mp3"` 或 `--voice-dir "../sound/voice"`。选项可以同时用，但两版音轨分开。未指定作者时留空。没有媒体依赖时去掉 `--video`、声音参数和 `--deep`，仍可制作两本 Word 和网页。

```text
out/
├── 课程名_重点汇编.docx
├── 课程名_提纲总结.docx
├── index.html             本机入口，连到两本书和已导出的视频
├── 随身复习.html          单文件内嵌动画、笔记、练习和选用的声音
├── 章节动画/01.html       每章可单独打开
├── 氛围动画/01.html
├── 章节视频/01.mp4        使用 --video 时生成
├── 氛围视频/01.mp4
├── 核对记录.md
├── timing.json            每幕起止与关键落点
└── manifest.json          文件校验值和输出范围
```

### 6　带到其他设备

```bash
python -m studio shelf ../out ../another-course --out ../我的期末复习.html
python -m studio pack ../out --out ../手机复习.zip
```

第一行可接一门或多门课。想保留配乐但去掉旁白时加 `--without-voice`，只想带走最小的无声单文件时加 `--silent`。只影响这份副本，不改原课。第二行只打包随身版和两本 Word。要带走全部媒体再加 `--full`。**复制单独的随身 HTML 就可以看动画。** 只有需要外部文件链接时才需要保留完整目录结构。手机文件预览器可能禁用脚本，用支持本地 HTML 的浏览器打开。

如果新课件到了，在新目录再做一份索引。保留旧稿，按 [验收说明](CHECKS.md) 进行修订。
