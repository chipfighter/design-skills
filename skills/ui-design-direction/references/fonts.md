# 字体与中文排版

## 选字体的规矩

- 从题材出发选，不从习惯出发。一两个家族就够；用两个就要明显不同。
- 下面的表是**核实过授权的候选，不是全部，也不是菜单**。固定从一张表里挑，用久了每个页面都会是这几十种字体。方向需要别的字体就另找，授权自己核实；每个项目尽量不要和上一个项目用同一套组合。
- 先确认字体有你要的字重（中文字体常只有一两个字重）和字符覆盖（标题字体常缺生僻字，`subset_font.py` 会列出缺的字）。
- 下面表里的授权都在 2026-11-24 核实过（Google Fonts 官方仓库的 METADATA 和各字体 GitHub 的许可证文件）。表外的字体，用前自己查授权；拿来做标志的字体，授权还要允许做标志。
- 近两年 AI 和创业公司页面里最常见的字体：Inter、Roboto、Poppins、Montserrat、Open Sans、DM Sans、Manrope、Outfit、Space Grotesk、Playfair Display、Fraunces、Instrument Serif。不是不能用，是用之前要说得出为什么这个题材需要它，而不是顺手拿来。

## 中文（简体）

| 字体 | 授权 | 从哪下载 | 用途 |
|---|---|---|---|
| 思源黑体 / Noto Sans SC | OFL | GitHub adobe-fonts/source-han-sans；Google Fonts | 字重齐全（Google Fonts 版是可变字体），正文和界面 |
| 思源宋体 / Noto Serif SC | OFL | GitHub adobe-fonts/source-han-serif；Google Fonts | 正文、长文、编辑感的标题 |
| 霞鹜文楷 LXGW WenKai | OFL | GitHub lxgw/LxgwWenKai | 楷体风格，文艺、阅读类 |
| 得意黑 Smiley Sans | OFL | GitHub atelier-anchor/smiley-sans | 窄长、带倾斜的黑体，标题 |
| 站酷小薇 LOGO 体 ZCOOL XiaoWei | OFL | Google Fonts | 标题，用前看样张 |
| 站酷庆科黄油体 ZCOOL QingKe HuangYou | OFL | Google Fonts | 圆润粗壮，标题 |
| 站酷快乐体 ZCOOL KuaiLe | OFL | Google Fonts | 活泼，标题 |
| 马善政毛笔楷书 Ma Shan Zheng | OFL | Google Fonts | 毛笔楷书，标题 |
| 志莽行书 Zhi Mang Xing | OFL | Google Fonts | 行书，标题 |
| 龙藏体 Long Cang | OFL | Google Fonts | 手写，标题 |
| 刘建毛草 Liu Jian Mao Cao | OFL | Google Fonts | 草书，标题 |

繁体和香港字形：LXGW WenKai TC、Chiron Hei HK、Chiron Sung HK，都是 OFL，在 Google Fonts 上。

**不在表里的原因**
- 霞鹜新晰黑、霞鹜新致宋：用的是 IPA 字体许可协议，条款和 OFL 不同，用前读原文。
- MiSans、HarmonyOS Sans、阿里巴巴普惠体、OPPO Sans：厂商说可以免费商用，但用的是各自的协议，条款不一样，没有逐条核实。用前到官方页面读协议原文。
- 微软雅黑、宋体、苹方等系统字体：授权跟着操作系统走。只能写进回退字体栈，不能当网页字体文件分发，也不能转成路径做标志。

## 英文（全部来自 Google Fonts，全部 OFL）

| 角色 | 字体 |
|---|---|
| 无衬线（界面、正文） | Instrument Sans（宽度轴）、Schibsted Grotesk、Hanken Grotesk、Familjen Grotesk、Bricolage Grotesque（光学尺寸和宽度轴，细节古怪）、Host Grotesk、Funnel Sans、Geologica（锐度和草书轴）、Onest、Golos Text、Albert Sans、Public Sans、IBM Plex Sans、Radio Canada Big、Rethink Sans、Chivo、Epilogue、Darker Grotesque、Mona Sans / Hubot Sans（宽度轴）、Atkinson Hyperlegible Next（重视易读性） |
| 宽度可变、窄体（标题） | Archivo（宽度轴）、Anybody（宽度变化很大）、Big Shoulders |
| 衬线（正文、长文） | Newsreader（光学尺寸）、Literata、Source Serif 4、Spectral、Libre Caslon Text、EB Garamond、Crimson Pro、Petrona、Besley、Brygada 1918、Gelasio、Alegreya、IBM Plex Serif |
| 展示衬线（大标题） | Young Serif、Gloock、Bodoni Moda |
| 等宽 | JetBrains Mono、IBM Plex Mono、Martian Mono（宽度轴）、Fragment Mono、DM Mono |
| 展示 | Funnel Display、Unbounded、Syne、Anton、Climate Crisis、Dela Gothic One、Shrikhand |

## 中英混排

- 字体栈里拉丁字体放前面，中文字体放后面，英文和数字才会用拉丁字体：`font-family: "Source Serif 4", "Noto Serif SC", serif;`
- 搭配时让两者的字重、笔画粗细对比、视觉大小接近。同一家族的中英文最省心（思源和 Source 系列）。
- 拉丁字体在中文旁边显得偏小或偏大时，用 `@font-face` 的 `size-adjust` 调整。
- **拉丁字体不要接管中文标点。** 拉丁字体排在前面时，中文里的引号、破折号、省略号会用它的字形显示，成了窄窄的西文样子。在拉丁字体的 `@font-face` 里加 `unicode-range: U+0000-2013, U+2015-2017, U+201E-2025, U+2027-FFFF;`，把 U+2014（—）、U+2018–201D（‘’“”）、U+2026（…）留给中文字体。页面里有英文段落时，英文段落单独设 `lang="en"` 和拉丁字体优先的字体栈。
- 中英文之间的空隙：较新的 Chromium 支持 `text-autospace`，用前查 MDN 上的支持情况。不支持的浏览器不处理也不影响阅读；不要为了它在内容里硬塞空格，除非内容本来就按这个规范写。

## 中文排版

- 正文 16px 起（手机上 16–17px），行高 1.7–1.9；每行 25–40 个字（约 `max-width: 35em`）。
- 段落之间用段间距，不用空行；首行缩进和段间距二选一。
- 中文正文适合两端对齐（`text-align: justify`）；英文多的段落会出现大空隙，那时改左对齐。
- 标点挤压：`text-spacing-trim`（Chromium 支持）让连续标点更紧凑；纯中文的标题可以加 `font-feature-settings: "palt"` 收紧标点和字距（字体要有这个特性，思源有）。**中英混排的标题不要加 `palt`**：中文冒号后面紧跟英文时会被挤成窄冒号（“带上:Coding”）。
- **断行**：浏览器在中文任意两个字之间都能断行，`text-wrap: pretty` 也挡不住拆词（“语／言”“那／一套”）和最后一行只剩一两个字。专有名词、容易被拆开的词、句尾三五个字，用 `<span style="white-space: nowrap">` 包住；截图时专门看每段最后一行，三档宽度都看。
- 强调：中文没有真斜体，`font-style: italic` 会被浏览器硬斜，很难看。用字重、颜色或着重号（`text-emphasis`）。
- 不要设置字体没有的字重，浏览器会伪造粗体。
- 标题可以加一点字距（0.02–0.08em）；正文不加。
- 竖排（`writing-mode: vertical-rl`）可以当设计手段，题材合适时再用。
- 引号全文统一用一种（“”或「」）。

## 网页字体加载

- 中文字体文件有几 MB 到十几 MB，必须处理：
  - 内容固定的页面：`py -3.12 scripts/subset_font.py 字体文件 --scan 页面目录 --out 字体目录`，只保留用到的字。脚本里拼出来、页面加载后才出现的文字（“已复制”“另外 4 个”之类），用 `--text` 补上；改完文案要重新子集化。字体声明了保留字体名时，用 `--family` 换名，`@font-face` 里也用新名字。
  - 内容会变的站点：按 unicode-range 分片（Google Fonts 处理中文就是这样），或者只给标题用网页字体，正文用系统字体。
- 中国大陆访问 Google Fonts 不稳定。面向国内用户的网站，字体自己托管（子集化后放在自己的服务器或国内 CDN）。Claude Artifact 页面的外部样式表只能来自 Google Fonts，国内读者可能加载失败，所以一定要写好系统字体回退。
- 系统字体回退栈：
  - 黑体类：`"PingFang SC", "Hiragino Sans GB", "Microsoft YaHei", "Noto Sans CJK SC", sans-serif`
  - 宋体类：`"Songti SC", "STSong", "SimSun", "Noto Serif CJK SC", serif`
- 下载字体只从上表写的来源下载：Google Fonts 的官方仓库（GitHub google/fonts），或者字体自己的 GitHub 发布页。
