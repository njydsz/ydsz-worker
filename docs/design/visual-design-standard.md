# 视觉设计标准（参考 Ydsz Receipt design-spec）

> 来源：`D:\Code\open\ydsz-receipt\docs\design-spec\`（stage1–stage4，确认状态 2026-12-14）。
> 适用范围：Ydsz Worker 控制台前端（`dashboard/`）新增或改造界面时的视觉基准。
> 落地时间：2026-12-21。默认品牌色已切换为暖红 `#E2472E`。

设计令牌是唯一取色来源：界面样式只允许引用下表的变量，不写死 hex（历史遗留的硬编码 hex 在改造时收敛）。

---

## 1. 色彩令牌

### 1.1 主色 brand（暖红 ramp）

| 变量 | 色值 | 用途 |
|---|---|---|
| `--brand-50` | `#FDF1EE` | 浅底（选中行、高亮背景、信息条） |
| `--brand-100` | `#FADED6` | hover 浅底 |
| `--brand-200` | `#F5C0B4` | 边框点缀、进度条轨道 |
| `--brand-300` | `#EF9C88` | 次要图形 |
| `--brand-400` | `#E97A63` | 图表辅助 |
| `--brand-500` | `#E2472E` | **主色**：按钮、选中态、图表主系列、图标强调 |
| `--brand-600` | `#C53A23` | hover / 按压、正文级红色文字与链接 |
| `--brand-700` | `#A32F1C` | 深强调 |
| `--brand-800` | `#7C2416` | 浅底上的深标题字 |
| `--brand-900` | `#52170E` | 浅底上的正文强调 |

说明：`#E2472E` 与白字对比度约 4.06:1（Receipt 文档标注约 3.9:1），适用于 ≥14px 加粗文本与大按钮；正文级红色文字统一用 `--brand-600`（约 5.25:1，AA）。

### 1.2 中性 gray

| 变量 | 色值 | 用途 |
|---|---|---|
| `--gray-50` | `#F7F8FA` | 页面底色 |
| `--gray-100` | `#F2F3F6` | 表头底、筛选条底、次级面 |
| `--gray-200` | `#E9EBF0` | 分隔线 |
| `--gray-300` | `#DFE2E9` | 输入框 / 控件边框 |
| `--gray-400` | `#C7CCD6` | 禁用边框、占位符 |
| `--gray-500` | `#9AA2B1` | 弱化图标 |
| `--gray-600` | `#7A8291` | 辅助文字 |
| `--gray-700` | `#5B6474` | 次文 |
| `--gray-800` | `#3C4453` | 正文次要 |
| `--gray-900` | `#1F2430` | 主文 |
| `--gray-950` | `#141821` | 深色容器底（备用） |

### 1.3 语义色

| 变量 | 色值 | 用途 |
|---|---|---|
| `--success-50` / `--success-600` | `#E7F5EC` / `#1F7A45` | 成功 / 启用 |
| `--warn-50` / `--warn-600` | `#FCF2DF` / `#B06A12` | 警告 / 待处理 |
| `--danger-50` / `--danger-600` | `#FCEBE9` / `#C53A23` | 危险 / 失败 / 停用 |
| `--info-50` / `--info-600` | `#E8F0FC` / `#245FB0` | 信息 / 管理域标记 |

规则：浅色底 + 同族深色字；同一语义在全站只有一种配色。

### 1.4 深色侧栏（Receipt 规范）

| 变量 | 色值 | 用途 |
|---|---|---|
| `--side-bg` | `#1B2030` | 侧栏底 |
| `--side-hover` | `#232A3D` | 导航项 hover |
| `--side-active` | `#E2472E` | 选中项底 |
| `--side-text` | `#AEB6C6` | 导航文字 |
| `--side-dim` | `#6E7788` | 分组名 / 次要信息 |
| `--side-line` | `rgba(255,255,255,.08)` | 分隔线 |

> Worker 现有侧栏为浅色（`--fn-sidebar-bg: #ffffff`，见第 8 节差异说明）；本节作为后续「深色侧栏」改造的基准，不要求立即切换。

### 1.5 表面与边框映射

| 变量 | 色值 |
|---|---|
| `--bg` | `#F7F8FA`（= gray-50） |
| `--panel` | `#FFFFFF` |
| `--panel-soft` | `#F2F3F6`（= gray-100） |
| `--border` | `#E9EBF0` |
| `--border-strong` | `#DFE2E9` |
| `--text` | `#1F2430` |
| `--text-2` | `#3C4453` |
| `--muted` | `#5B6474` |
| `--faint` | `#7A8291` |

---

## 2. 字体与排版

```
--font: -apple-system, BlinkMacSystemFont, "Segoe UI", "PingFang SC",
        "Hiragino Sans GB", "Microsoft YaHei", "Source Han Sans SC", sans-serif;
--mono: "Cascadia Mono", "JetBrains Mono", Consolas, "Courier New", monospace;
```

字阶（字重 400 / 600；数字统一 `font-variant-numeric: tabular-nums`）：

| 规格 | 字号 / 行高 | 用途 |
|---|---|---|
| text-xs | 12 / 1.4 | 表头、标签、辅助 |
| text-sm | 12.5 / 1.5 | 密集列表、副标题 |
| text-base | 13.5 / 1.5 | 正文、表单、按钮 |
| title-card | 14 / 1.4，600 | 卡片标题 |
| title-page | 19 / 1.3，600 | 页面标题 |
| stat-value | 23 / 1.2，600 | 统计数值 |

---

## 3. 间距 / 圆角 / 尺寸

- 间距节奏：4 / 8 / 12 / 16 / 20 / 24 / 32。
- 圆角：输入框 6、按钮 8、筛选条 8、卡片 12、弹窗 12、胶囊 999。
- 控件高度：sm 29、md 34、lg 40。
- 侧栏宽 224px、顶栏高 54px、内容最大宽 1320px、内边距 20px 22px。

---

## 4. 基础组件

- **按钮** `.btn`：线框（`--border-strong`）、白底、radius 8、高 34；`.primary` 实心 `--brand-500` 白字，hover `--brand-600`；`.danger` 用 `--danger-600` 文字 + 浅红边；每屏只有一个 primary；列表行内动作用文字链接。
- **输入 / 选择 / 文本域**：高 34、radius 8、边框 `--border-strong`；focus 边框 `--brand-500` + `box-shadow: 0 0 0 3px rgba(226,71,46,.13)`；校验失败用 `--danger-600`。
- **开关 / 复选 / 单选**：switch 36×20 轨道、开 `--brand-500`；checkbox / radio `accent-color: --brand-500`，尺寸 15。
- **状态标签 pill**：药丸形 11.5px / 500，五类语义——绿（启用/运行中）、灰（停用/隐藏）、橙（试用/待处理/警告）、蓝（管理域/绑定角色）、红（异常/失败）。

---

## 5. 复合组件

| 组件 | 规范 |
|---|---|
| 卡片 `.card` | 白底、1px `--border`、radius 12、padding 14 16；禁止卡片套卡片 |
| 页头 `.page-head` | 左 `.title-page` + `.sub`（12.5，`--faint`）；右操作区，主按钮在最右 |
| 筛选条 `.filter-bar` | 底 `--panel-soft`、radius 8、padding 10 12、gap 10；控件高 32 |
| 统计卡 `.stat` | 白底、radius 12、padding 13 15；value 23px 600 tabular；网格 ≥1200px 4 列 / 768–1200 2 列 / <768 1 列 |
| 表格 `.tb` | 表头 `--panel-soft` 底、11.5px `--muted` 600；单元格 padding 10、下边框 `--gray-200`、hover `--panel-soft`；数字列右对齐 + tabular；行选中底 `--brand-50` |
| 分页 `.pager` | 「共 N 条」+ 页码 + 上/下一页（sm），总数 `toLocaleString` |
| 空状态 `.empty` | 居中、`--faint` 12.5px，含一句下一步引导 |
| notice / toast | notice 卡片级反馈条 4 类语义 radius 8 padding 9 12；toast 右上角深底 `#1F2430` 白字 |
| modal | 遮罩 `rgba(15,20,32,.45)`；白底 radius 12、max-width 560（特殊放宽 720/780）；底部右对齐操作区 |
| 状态胶囊 `.stat-chip` | 顶栏全局状态；浅底 + 边框，告警变体用 warn 配色 |

---

## 6. 图标系统

统一 16px 线性 SVG，`stroke-width: 1.6`、圆头圆角、`currentColor`；禁止用 emoji 作为功能图标。

---

## 7. Worker 落地映射（现状）

Worker 前端已有「Ydsz Design System v3」双层令牌体系，本次按 Receipt 规范接入：

| 层 | 位置 | 说明 |
|---|---|---|
| 调色板定义 | `dashboard/src/styles/themePalettes.ts` | 新增 curated palette `ember`（`#E2472E`），设为 `DEFAULT_PALETTE`；Ant Design 令牌 light/dark 双套 |
| CSS 变量 | `dashboard/src/styles/theme-vars.css` | `:root`/dark 默认块改为 ember 值；新增 `html[data-palette="ember"]` 明暗两块（与 yuanbao 等旧调色板并存） |
| 语言包 | `dashboard/src/locales/{zh,en}.json` → `header.palette.ember` | zh「暖红」/ en「Ember」 |
| 启动fallback | `themePalettes.test.ts` | 默认调色板断言；ember 与 rose 一样豁免「白字 AA ≥4.5」守卫（依据 Receipt §1.1 的对比度口径） |
| 老用户迁移 | `dashboard/src/styles/appearanceStorage.ts` | `yuanbao` 作为已退役默认品牌，读取时别名映射到 `ember`，并由 `loadAppearanceOnBoot()` 回写，完成一次性迁移 |
| 中性色令牌 | `theme-vars.css` + 全量硬编码收敛（59 处） | light 文本/边框/背景切换到 Receipt gray ramp（#1F2430…#F7F8FA）；暗色画布表面保持 v3 |
| 深色侧栏 | `theme-vars.css`、`Sidebar.module.less`、`SidebarCollapsedIconNav.tsx`、`AvatarDropdown.module.less`、`SidebarNavCustomizer.module.less` | 导航栏固定深色 #1B2030 / hover #232A3D / 选中 #E2472E + 白字；明/暗主题一致；内嵌会话列表局部重着色避免深底深字 |
| 品牌资产 | `dashboard/public/logo_vertical_*.svg`、`logo_horizontal_*.png`、`ydsz-favico.svg`、`pwa-*.png`、`apple-touch-icon.png`、`favicon.ico`、`ydsz-mascot-*.png/.webp`、`desktop/src/assets/{tray-icon,ydsz-mascot-*}`、`desktop/src/build/appicon*.png` | 绿色标记改暖红 ramp（主标记精确 #E2472E，浅色变体 #FDF1EE/#F5C0B4/#FADED6）；2026-12-23 起上游章鱼（Octop） mascot 全面替换为品牌萌宠「小精灵」（矢量源 `docs/design/mascot/`），并同步桌面 App 图标族（托盘/template/appicon），章鱼 WebM 已移除 |
| 预启动/离线/桌面壳 | `dashboard/index.html`、`dashboard/public/offline.html`、`desktop/src/assets/index.html` | 启动环、离线页按钮、桌面壳 `--brand` 同步为暖红 |

映射约定：

- `#E2472E` → `--fn-color-brand` / `--fn-primary` / `--fn-border-focus` / Ant `colorPrimary`；
- `#C53A23` → hover/active、`--fn-text-brand`、`--fn-tag-channel-text`、light `colorLink`；
- `#A32F1C` → active；
- `#FDF1EE` → 品牌浅底（选中行、高亮背景；侧栏选中为品牌实心 + 白字）；
- 暗色模式文字/链接用提亮色 `#F08A72`（保证深底可读性）。

## 8. 仍保留的差异（有意为之）

- 圆角/控件尺寸：维持 v3 现值（卡片 12px、输入 5/8、radius 5/8/12/18），Receipt 规范作新增组件参考。
- 语义色取值：状态色（success/warn/danger/info）仍用 v3 既有色值，本次只对齐品牌与中性色；如需全量切换可按第 1.3 节替换。
- 暗色画布表面：Receipt 未定义主内容区暗色表面，v3 的 `#0e0e0e/#141414` 体系保留；仅侧栏按规范固定深色。
- `yuanbao` 调色板仍可选择（老数据显式选择者除外，见迁移规则），但不再是默认。

## 9. 变更记录

- 2026-12-21：依据 Receipt `design-spec` 建立本文档；默认品牌由元宝绿 `#008055` 切换为暖红 `#E2472E`（palette `ember`）。
- 2026-12-21（收尾对齐）：新增 `yuanbao→ember` 一次性迁移；中性色令牌与 59 处硬编码切到 Receipt gray ramp；导航侧栏改为 Receipt 深色 rail（明/暗一致）；Logo / favicon / 托盘与桌面图标改暖红；同步修复测试基建（DOMMatrix 桩、LazyMarkdown 等待、过期断言）后全量 267 文件 / 1417 用例通过。
- 2026-12-23：图标体系刷新——新增 `icon-vars.css` 粉彩背景变量，频道/供应商/技能/存储 SVG 与 favicon / PWA / apple-touch-icon / Logo 更新；吉祥物与桌面图标素材刷新。前端测试基线更新为 296 个测试文件。
