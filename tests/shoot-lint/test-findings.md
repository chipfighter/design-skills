# shoot.mjs 可读性检查的回归页面

改了 `ui-design-direction/scripts/shoot.mjs` 就跑这两个页面，对照下面的预期。

```powershell
node ..\..\skills\ui-design-direction\scripts\shoot.mjs bad.html --out $env:TEMP\shoot-bad --widths 375,1440 --click "#open"
node ..\..\skills\ui-design-direction\scripts\shoot.mjs clean.html --out $env:TEMP\shoot-clean
```

## bad.html：故意埋的毛病，每一条都要报出来

| 埋的毛病 | 预期提示 |
|---|---|
| `.lead` 浅灰字 | 文字对比度 2.32:1（暗色 2.53:1） |
| 输入框占位文字 #ccc | 占位文字对比度 1.61:1 |
| `.tag` 10px | 字号 10px |
| `.tight` 行高 1.15 | 正文行高 1.15 倍（中文要 ≥1.4） |
| `.ghost` opacity 0 | 首屏有内容停在透明状态 |
| 输入框 14px | 只在 375 报：窄屏上输入框字号 14px |
| h1 在 x=40，h2 在 x=44，卡片在 x=46 | 左边缘只差 4px、2px 各一条 |
| 弹窗里的提交按钮被挤到下面 | `--click "#open"` 之后：按钮要滚动才够得着 |
| `.later` 在首屏以下 opacity 0 | 不算问题，只在备注里记"整页图里有 1 块内容是透明的" |

不该报的：压在渐变上的浅色字（`.photo p`）、渐变色的标题（`.gradtext`），底下是渐变，脚本跳过。

## clean.html：0 条提示

375、768、1440 × 亮暗色都应该是"可读性提示 0"。

## 2026-11-29 第一次跑

- bad.html 埋的 8 类全部报出，渐变上的字没误报；clean.html 和 `tests/lodestar-web/site/index.html` 都是 0 条。
- 发现并修了三处：左边缘对齐一开始把按钮里的字、卡片里的字和页面正文混在一起比，干净页误报了 3px；改成按所在的框分组比。遮字版漏了下拉框里的字（不是文本节点）和 `::before` 里的计数器序号；补上后，网格里跨两行的序号色块被拉长，改成只缩伪元素自己的框。
- 没覆盖到的：图片、视频、渐变上的字的对比度（跳过不报，要人看）；`::before` 里的字只进遮字版，不查对比度和字号。
