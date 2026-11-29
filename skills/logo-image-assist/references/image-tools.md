# 选生图工具

两个设计技能都只要求一件事：拿到图片文件，放进约定的文件夹（logo 用 `design/logo/raw/`，界面用 `design/mood/`）。后面的步骤只读文件夹，不关心图是哪个工具画的。按下面的顺序选。

开始前先读 `~/.claude/design-taste/learnings.md`，里面有以前实测过的模型表现。

## 1. 会话里已有的生图工具

用 ToolSearch 搜 `image generate`、`生图`、`generation` 找延迟加载的工具，读它的说明后照做。已知的一个：

**LibTV**（`mcp__libtv__*`）
- 文生图：`doctor` → `create_project`（或 `target_project` 选定已有项目）→ `search_models`（nodeType=image）→ `get_model` 读参数 → `generation_submit`（`request={model, prompt, params}`，`params` 里写 `count` 和需要改的 `ratio`）。
- 取图：`task_status` 等到 `TERMINAL_READY`，再 `read_node` 读出节点里的图片网址，用 curl 下载到 `raw/`。出完核对实际张数。
- 张数要显式写；会消耗账户积分。
- **费用**：LibTV 的 MCP 工具不显示图片单价，也查不到账户余额（2026-11-24 查过）。花积分前先看 `learnings.md` 有没有这个模型的单价；没有就告诉用户“单价未知”，请他在 LibTV 网页的积分明细里看一下这次扣了多少，再把“模型、比例、画质、每张积分”记进 `learnings.md`。

## 2. 用户已经配好的命令行或脚本

比如项目里已有调用某个图像 API 的脚本，密钥在环境变量里。不要向用户要 API 密钥，也不要把密钥写进文件或对话。

## 3. 手动

把提示词直接贴给用户，说明每份要几张、什么比例，请他在任何工具（ChatGPT、即梦、Midjourney、Gemini 等）里生成，放进约定的文件夹后告诉你。

## 参考图生成（图生图）

上色探索、要某个方案的变体时用：把选中的方案当参考图，让模型在它的基础上改。

- 先确认工具支持参考图。不支持就只用 `color_variants.py` 在 SVG 上试色。
- 参考图用 `review_sheet.py --save-marks` 存下来的单个标志（已经去掉说明文字），不要用整张合集图。
- **LibTV 的做法（还没实测过，第一次用时把结果写进 learnings.md）**：
  1. `upload_ticket`（file_name、file_size）拿到上传地址，用 curl 把文件 PUT 上去；
  2. `upload_complete`（path、upload_id）拿到 `file_ref`；
  3. `upload_media`（fileRef、name、projectId）把图放到画布上，得到图片节点 ID；
  4. `create_node`：`nodeType=image`，`model` 用支持参考图的模型，`left=[图片节点 ID]`，提示词里用 `{{Node 图片节点ID}}` 指向参考图，`params={"count": 1}`，`run=true`；
  5. 照文生图的方法取图。

## 选模型看什么

先读模型自己的说明，再看 learnings.md 里的实测记录：

| 需要 | 说明里找这些字眼 |
|---|---|
| 英文字母拼对 | 文字准确、排版 |
| 中文标题字 | 明确写支持中文文字或中文排版 |
| 扁平、矢量感 | 平面设计、图标、海报；写“电影质感”“写实”的不合适 |
| 透明背景 | 透明背景 |
| 参考图生成 | 编辑、参考图、多图参考 |

美学强、文字弱的模型（偏艺术风格那类）适合图形标，不适合字标。

## LibTV 模型参考

这是 2026-11-24 查到的列表，用前用 `search_models` 重新确认，模型会变：

- 文字准、排版强：Qwen image 3.0（`qwen-image-3`）、Seedream 5.0 Pro（`doubao-seedream-5-0-pro`）、General image V2.1（`nebula-2.1`）
- 细节和复杂指令：Lib Image 2.6 Pro（`lib-image-2.6-s`）、General image Pro（`nebula-ultra`，已实测，见 learnings.md）
- 透明背景：Seedream 5.5（`doubao-seedream-5-5`）
- 美学强、文字弱：Style Image V8.2（`mj-v8.2`）
- 编辑、多图参考：MiniMax H3 Image（`minimax-h3-image`）、Qwen image Edit（`qwen-edit`）

## 参数

比例和分辨率用模型默认值，合集图需要竖版时才改比例。不要擅自选最高档或更多张数。
