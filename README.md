<div align="center">

<img src="assets/banner.svg" width="100%" alt="design-skills: 界面和标志，先定方向再动手 · UI and brand marks: direction before pixels.">

[![Skills](https://img.shields.io/badge/skills-2-16161D)](#skills) [![License: MIT](https://img.shields.io/badge/license-MIT-16161D)](LICENSE) [![Claude Code](https://img.shields.io/badge/Claude_Code-skills-E4533A)](#install) [![Codex](https://img.shields.io/badge/Codex-skills-E4533A)](#install)

</div>

做网页、应用界面、logo 和成套图标时用的技能。两个都先定方向、初稿先给你看，交付前用脚本截图和核对图自查。

<sub>Skills for web and app UI, logos and icon sets. Both settle a direction first, show you a draft, and check themselves with scripted screenshots and review sheets before delivery.</sub>

<a id="skills"></a>

## 技能 · Skills

<table>
<tr>
<td width="96" align="center"><img src="assets/frames/ui-design-direction.svg" width="84" alt=""></td>
<td><a href="skills/ui-design-direction/SKILL.md"><b>ui-design-direction</b></a> · 界面<br>
网页和应用界面的设计流程：先理清内容结构，用题材原料和竞品反面清单定方向，按字体表和中文排版规则实现，再用脚本截多宽度、亮暗色和交互状态，初稿先给你看。<br>
<sub>A web and app design process: content first, a direction from subject matter and a competitor anti-list, Chinese typography rules, scripted multi-width light/dark screenshots, and a draft for you before polish.</sub></td>
</tr>
<tr>
<td width="96" align="center"><img src="assets/frames/logo-image-assist.svg" width="84" alt=""></td>
<td><a href="skills/logo-image-assist/SKILL.md"><b>logo-image-assist</b></a> · 标志<br>
用生图模型给 logo、字标、标题字批量找方向，挑选后重建成干净的 SVG；也做风格统一的成套图标：宫格生图、切图去底、逐个核对。<br>
<sub>Explores logo, wordmark and title-type directions with image models and rebuilds the picks as clean SVG; also makes consistent icon sets.</sub></td>
</tr>
</table>

<a id="install"></a>

## 安装 · Install

**让 AI 帮你装**：把这句话发给 Claude Code 或 Codex，默认装上这里的全部技能；只想装其中几个，就在后面写上名字。

```text
帮我安装这个仓库里的技能：https://github.com/chipfighter/design-skills
```

<sub>Or in English: “Install the skills from https://github.com/chipfighter/design-skills”. Add names to install only some.</sub>

**手动装**：把 `skills/` 里要用的文件夹整个复制过去，然后重开一个会话。

| 客户端 · Client | 复制到 · Copy into |
|---|---|
| Claude Code | `~/.claude/skills/<名字>/` |
| Codex | `~/.agents/skills/<名字>/` |

<details>
<summary>给安装它的 AI · For the installing agent</summary>

只装 `skills/` 下的文件夹，每个都整个复制，里面的文件一个不落；仓库里其他东西不用装。用户没说装哪个就全部装上。目标位置已有同名文件夹时，先问用户是覆盖还是保留。装完提醒用户重开会话。

<sub>Install only the folders under `skills/`, each copied whole with every file inside; nothing else in the repo is needed. Install all of them unless the user named some. Ask before replacing a folder of the same name, and remind the user to start a new session.</sub>

</details>

## 需要什么 · Requirements

- Python 3.12：<code>pip install pillow numpy vtracer fonttools brotli uharfbuzz</code>，切图、描图、文字转路径、字体子集化用。<sub>Python 3.12 and these packages.</sub>
- Node 22+ 和 Chrome 或 Edge：截多宽度、亮暗色截图的脚本用。<sub>Node 22+ and Chrome or Edge for the screenshot script.</sub>
- 生图工具：找方向、做情绪板时用，没有时技能会把提示词交给你。<sub>Any image model, optional.</sub>
- logo-design 技能：logo-image-assist 选定方向后交给它出正式文件，链接在下面。<sub>The logo-design skill, which finishes what logo-image-assist starts.</sub>

## 搭配 · Works well with

这些不是我写的，和这里的技能一起用效果更好。<sub>Not mine; they pair well with the skills here.</sub>

- [frontend-design](https://github.com/anthropics/claude-plugins-official/tree/main/plugins/frontend-design)：Anthropic 官方插件，ui-design-direction 和它一起用。 <sub>Anthropic's plugin; ui-design-direction runs alongside it.</sub>
- [logo-design](https://github.com/kaankiziltug/logo-design-skill)：logo-image-assist 找完方向后交给它收尾。 <sub>logo-image-assist hands the chosen mark to it for finishing.</sub>

`tests/` 里是这两个技能的实测记录和脚本回归用例。 <sub>`tests/` holds field-test notes and regression cases for the scripts.</sub>

## 同系列 · Series

- `01` [aigc-skills](https://github.com/chipfighter/aigc-skills) — 把 AI 生图生视频，变成可以导演的事 · 9 个技能
- `02` [video-skills](https://github.com/chipfighter/video-skills) — 用代码做有风格的短视频 · 2 个技能
- `03` **design-skills**（这里）— 界面和标志，先定方向再动手 · 2 个技能
- `04` [coding-skills](https://github.com/chipfighter/coding-skills) — 让编程 agent 守住工程的基本功 · 6 个技能

## 许可 · License

MIT，见 [LICENSE](LICENSE)。
