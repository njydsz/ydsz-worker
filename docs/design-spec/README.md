# Ydsz Worker 设计规范（design-spec）

> 形态与结构仿照 `ydsz-receipt/docs/design-spec/`，内容以 **Ydsz Worker 已落地实现** 为准。
> 来源基线：Receipt `docs/design-spec`（2026-12-14 确认版）——主色暖红 `#E2472E`、中性 gray ramp、深色侧栏。
> 确认状态：**已确认并落地**（2026-12-21）。默认品牌 `ember #E2472E`；导航侧栏深色 `#1B2030`；实现位于 `dashboard/`。

## 文件地图

| 文件 | 内容 | 对应 receipt |
|---|---|---|
| [`stage1-tokens-and-shell.md`](stage1-tokens-and-shell.md) | 色彩令牌 / 字体 / 间距圆角 / 基础与复合组件 / 图标 / 应用外壳 / 主题机制 | `stage1-tokens-and-shell.md` |
| [`stage2-console-pages.md`](stage2-console-pages.md) | 控制台页面模板分类、逐页要点、跨页约定、改造顺序 | `stage2-admin-pages.md` / `stage3-tenant-pages.md` |
| [`window-chrome.md`](window-chrome.md) | 桌面壳、PWA、离线页、启动 splash | `window-chrome.md` |

更早的对照文档 [`docs/design/visual-design-standard.md`](../visual-design-standard.md) 保留为「Receipt 规范 → Worker 落地」的差异记录；本目录为**唯一权威规范**。

## 设计原则

1. **令牌唯一**：界面取色只允许来自 `theme-vars.css` 的 `--fn-*` 变量；品牌色另由 `themePalettes.ts` 生成 Ant Design 令牌。禁止在组件里写死 hex（新增代码零容忍，存量逐步收敛）。
2. **一个品牌 ramp**：全站仅一条暖红 ramp；语义色独立成族，不与品牌色混用。
3. **深色侧栏恒定为深色**：明 / 暗主题只改变内容画布，导航 rail 始终 `#1B2030`。
4. **组件语义化**：卡片 / 页头 / 筛选条 / 表格统一类名与令牌，不复制私有样式。
5. **可访问性**：正文级红色文字用 `#C53A23`（AA）；图标线性，禁止 emoji 作为功能图标。

## 主题机制速览

- 调色板：`ember`（默认）+ `rose / tech / indigo / teal / violet / emerald / yuanbao / amber / slate` + `custom`，定义在 `dashboard/src/styles/themePalettes.ts`。
- 存储：`localStorage["theme"] = { preference: system|light|dark, palette, customColor }`；旧值 `yuanbao` 读取时迁移为 `ember`（一次性回写）。
- CSS 变量：`:root` / `html[data-theme="dark"]` 为默认块，`html[data-palette="<key>"]` 覆盖品牌相关令牌。
- 预启动：`index.html` 内联脚本在首帧前解析主题，避免闪烁。

## 维护约定

- 改令牌 → 只改 `theme-vars.css` 与 `themePalettes.ts`；改组件规范 → 先改本文档，再改代码。
- 验证：`cd dashboard && npx tsc -b && npx vitest run`（全量 267 文件 / 1418 用例基线）。
- 涉及构建产物时，按仓库既有「dashboard rebuild」流程重生 `src/ydsz/dashboard/`。
