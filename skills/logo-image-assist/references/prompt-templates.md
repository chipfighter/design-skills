# 合集图提示词

## 先记住这五条（都来自实测）

1. **只写想要什么，不点名禁用的东西。** 在 Avoid 里点名的符号，模型照样会画出来：提到一个词，就是在提示它画。反面清单只在挑选时用。
2. **不举具体例子。** 提示词里举的例子会被大量照抄，一张合集图里大半方案都变成那个例子。改成逐格写不同的子想法，每格一个，互相拉开。
3. **写明是数字文件。** 不写的话，模型可能画成一张拍在桌上的打印海报（有纸张、阴影、灰底）。
4. **写明顶部不要标题。** 不写的话，模型会自己加一行“某某 Logo Concepts”之类的标题。
5. **一张图只放一个方向。** 把多个方向塞进一张，每个只出一两个，看不出方向本身行不行。

模型不一定按要求的行列数排，这没关系，`split_grid.py` 会自动识别。

## 标志合集图

多数模型对英文提示词更稳；品牌名照原样写，放进引号。

```
A flat digital artwork file viewed straight-on: a logo concept sheet for a brand called "{NAME}".
Plain white background, no paper texture, no frame, no title or heading at the top.
{N} logo concepts in a grid of {COLS} columns and {ROWS} rows; each concept is centered in its own
cell with generous white space, with the name "{NAME}" set small underneath in a clean sans-serif.
（中文品牌名：把最后半句换成 “with no text under the marks”，或者把 {NAME} 换成拼音、英文名。）
Shared direction: {这个方向的一句话：标志类型 + 构成手法 + 题材原料里的元素}.
Each cell explores a different idea:
1. {子想法 1}
2. {子想法 2}
...
{N}. {子想法 N}
Style: {风格描述，优先来自题材原料，见文末“方向词汇”}. Flat solid {COLOR}, crisp vector edges, consistent scale and stroke weight
across the sheet; every concept simple enough to read at 16 pixels.
```

- {N} 建议 9–12。3×3 用 1:1，3×4 用 3:4。格子越少，每个方案画得越细。
- {COLOR}：黑色方向写 `black`；颜色参与构成的方向写具体的颜色名和色值，写成 `two colors only: <颜色名> <色值> and <颜色名> <色值>`。
- **子想法怎么写**：每条一句话，写构成而不是写结果。从题材原料和构成手法里组合，相邻两条不要用同一种手法。下面是一个虚构方向的写法示范（“用尺子的刻度构成字母 M”）：
  1. M 的两条竖画由等距的刻度线组成，中间的 V 是实心的
  2. 刻度线长短交替，长线的端点连起来刚好是 M 的轮廓
  3. 只画半个 M，另一半由一排刻度线的空隙补出来
  ……
  示范只说明格式，别把里面的内容搬到真实项目里。

## 颜色参与构成的方向

```
… Shared direction: {方向}. Color is part of the idea: {颜色在这里表达什么，写成
“<哪一部分> in <颜色名> <色值>, <另一部分> in <颜色名> <色值>”}.
Each cell explores a different idea: …
Style: {风格描述}. Flat solid colors only, exactly these {颜色数} colors on white, crisp vector edges, …
```

## 中文标题字合集图

```
A flat digital artwork file viewed straight-on: a custom Chinese title lettering sheet for the
characters 「{TEXT}」 ({字数} characters). Plain white background, no paper texture, no frame,
no title at the top. {N} variations in a grid of {COLS} columns and {ROWS} rows; every variation
spells exactly 「{TEXT}」 with correct strokes.
Each cell uses a different stroke treatment:
1. {笔画处理 1，例如 uniform-weight geometric strokes with squared ends}
2. {笔画处理 2}
...
Style: {风格描述}. Flat solid black, crisp vector edges.
```

- 要的字放在「」里并写明字数，模型更不容易漏字、加字。
- 选文字能力强的模型（见 `image-tools.md` 和 `learnings.md`）。出图后逐字核对笔画。

## 成套图标合集图

流程见 `icon-set.md`。一张图只放一个方向，和标志合集图一样；不同的是每格画的是**不同的图标、同一种风格**。

```
A flat digital artwork file viewed straight-on: an icon set sheet, {N} icons in one shared style.
A {GRID} grid on a perfectly uniform flat background of exact color {BG}, with no gradient, vignette,
texture or lighting on the background. Generous equal gaps between cells; each icon is centered in its
own cell and fills about 60% of the cell; all icons have the same visual size. No grid lines, frames,
title, labels, numbers or any text, and no shadow cast onto the background.
Style: {画法和材质，来自方向和题材原料}.
Construction: {把 spec.md 压成一两句：线宽占图标的比例、端点和转角、一个圆角、角度、细节预算、视角、共用部件、母题放在哪}.
Colors: use only these colors: {主体 <颜色名> <hex>}; {点缀 <颜色名> <hex>}, lighter and smaller than the main shapes.
Keep the saturation exactly as given.
The {N} icons in row-major order:
1. {名字}: {具体画什么}
2. …
{N}. …
```

- {GRID}：`4x4`（16 个）或 `3x3`（9 个），方向小样用 `2x2`。{BG} 默认 `#808080`，按 `icon-set.md` 的规范换。
- 颜色不锁死的风格（立体渲染、写实）把 Colors 一行改成写颜色关系，比如主色调和光线方向。
- 不满一张时，在最后加一段（中心位置：第 c 列 x = (c − 0.5) ÷ 列数 × 100%，行同理；4×4 是 12.5%、37.5%、62.5%、87.5%）：
  ```
  This is still a full {GRID} sheet with {总格数} cells. Draw only icons 1–{N}, in row-major order, each
  centered exactly at its cell center: icon 1 at x=12.5%, y=12.5%; icon 2 at x=37.5%, y=12.5%; …
  Every remaining cell stays plain background.
  ```
- 模板里的 “no text, no labels, no shadow cast onto the background” 和标志模板的 “no title” 一样，说的是不要加通用的东西，不是点名某个具体符号。第 1 条照常守：提示词里不写“不要画火箭”这类具体的东西。
- 立体渲染风格在 Style 里写 “no ground or contact shadow”，能减轻投影，但减不干净；能直接出透明背景的模型更好。

## 上色探索（图生图，参考图是选中的黑色方案）

```
Recolor the logo in the reference image without changing its shape, proportions or spacing.
Show {N} color versions side by side on one sheet, each on its own background tile:
1. {底色} background, {主色} shape, {强调色} on {哪个部分}
2. …
Flat solid colors, crisp vector edges, no gradients, no added elements.
```

最后一句的 “no gradients, no added elements” 是例外：这里说的是不加东西，不是点名某个具体符号，实测前先保留，效果记进 `learnings.md`。

## 方向词汇

**风格先从题材原料里找。** 把 `refs/raw-material.md` 里那件东西直接描述出来写进 Style：它是什么材质、用什么工艺做的、哪个年代的、上面的字和记号是怎么做出来的。这样的风格是这个项目独有的。现成的流派名只在描述不清时借来补一句。

下面的词只是例子，帮你把描述说准，**不是菜单，不必从中选**。固定从一份清单里挑，用久了每个项目的方向都会在这几个词里打转。同一个项目的几个方向之间，构成手法和风格描述都要拉开。

- 标志类型（这是分类，不是风格，照常用）：lettermark (single initial), monogram (two letters), wordmark, abstract symbol, pictorial symbol, emblem / badge, mascot (simple flat character), combination mark
- 构成手法（例子）：negative space cut, monoline, modular grid construction, compass-and-ruler geometry, stencil breaks, custom ligature, interlocking forms, rotational symmetry, overlapping planes, overprinted color, dot module, single continuous line
- 借来补充的流派、年代说法（例子）：Swiss modernism, Bauhaus, Art Deco lettering, constructivism, 1930s Shanghai Republic-era Chinese lettering（民国美术字）, Ming-dynasty woodblock print type（明体刻本）

不写在世设计师或具体公司的名字。用了哪些风格描述，写进 `brief.md`，挑选时能对上号。

## 选中以后

- 要某个方案的变体：用图生图，写 “keep the overall structure, vary only {要变的部分}”。
- 上色（需求里要颜色时才做）：先用 `color_variants.py` 在 SVG 上试（不花积分，形状不变）；想要更自由的探索再用上面的图生图模板。
