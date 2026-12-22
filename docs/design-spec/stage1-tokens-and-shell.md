# 阶段 1 · 设计令牌与应用外壳

> 范围：全局设计系统（色彩 / 字体 / 间距 / 组件）+ 应用外壳（深色侧栏、顶栏、内容区、主题机制）。
> 基线：Receipt `design-spec` stage1（暖红 `#E2472E` + gray ramp + 深色侧栏）；Worker 已按该基线落地（2026-12-21）。
> 维护口径：本文档为规范来源；实现见 `dashboard/src/styles/themePalettes.ts`、`dashboard/src/styles/theme-vars.css`。

---

## 1. 色彩令牌

界面取色只允许来自下表变量；组件不写死 hex。品牌色单一暖红 ramp，语义色独立，导航 rail 单独 ramp。

### 1.1 主色 brand（暖红）

| 变量 | 色值 | 用途 |
|---|---|---|
| `--brand-50` | `#FDF1EE` | 浅底（选中行、高亮背景、信息条） |
| `--brand-100` | `#FADED6` | hover 浅底 |
| `--brand-200` | `#F5C0B4` | 边框点缀、进度条轨道 |
| `--brand-300` | `#EF9C88` | 次要图形 |
| `--brand-400` | `#E97A63` | 图表辅助 |
| `--brand-500` | **`#E2472E`** | 主色：按钮、选中态、图表主系列、图标强调 |
| `--brand-600` | `#C53A23` | hover / 按压、正文级红色文字与链接 |
| `--brand-700` | `#A32F1C` | 深强调 |
| `--brand-800` | `#7C2416` | 浅底上的深标题字 |
| `--brand-900` | `#52170E` | 浅底上的正文强调 |

说明：`#E2472E` 与白字对比度约 4.06:1，用于 ≥14px 加粗文本 / 大按钮可接受；正文级红色文字统一用 `--brand-600`（AA）。暗色模式文字 / 链接使用提亮色 `#F08A72`。

### 1.2 中性 gray

| 变量 | 色值 | 用途 |
|---|---|---|
| `--gray-50` | `#F7F8FA` | 页面底色（`--fn-bg-page` / `--bg-secondary`） |
| `--gray-100` | `#F2F3F6` | 表头底、筛选条底、次级面（`--panel-soft`） |
| `--gray-200` | `#E9EBF0` | 分隔线 / 常规边框 |
| `--gray-300` | `#DFE2E9` | 输入框 / 控件边框 |
| `--gray-400` | `#C7CCD6` | 禁用边框 |
| `--gray-500` | `#9AA2B1` | 占位符、弱化图标 |
| `--gray-600` | `#7A8291` | 辅助文字（quaternary） |
| `--gray-700` | `#5B6474` | 次文（tertiary） |
| `--gray-800` | `#3C4453` | 正文次要（secondary） |
| `--gray-900` | `#1F2430` | 主文（primary） |
| `--gray-950` | `#141821` | 深色容器底（备用） |

### 1.3 语义色（现状基线）

| 语义 | 底 / 边框 | 文字 | 用途 |
|---|---|---|---|
| success | `#ECFDF5` / `#6EE7B7` | `#10B981` | 成功 / 启用 |
| warning | `#FFFBEB` / `#FCD34D` | `#D97706`（图标 `#F59E0B`） | 警告 / 待处理 |
| danger / error | `#FEF2F2` / `#FCA5A5` | `#EF4444` | 危险 / 失败 / 停用 |
| info | `#EFF6FF` / `#93C5FD` | `#3B82F6` | 信息 / 管理域标记 |

规则：浅色底 + 同族深色字；同一语义全站一种配色。若后续对齐 Receipt 语义 ramp（`#1F7A45` / `#B06A12` / `#245FB0`），改动限定在 `theme-vars.css`。

### 1.4 深色导航 rail

| 变量 | 色值 | 用途 |
|---|---|---|
| `--side-bg` | `#1B2030` | 侧栏底（明 / 暗主题一致） |
| `--side-hover` | `#232A3D` | 导航项 hover |
| `--side-active` | `#E2472E` | 选中项底（实心品牌色） |
| `--side-text` | `#AEB6C6` | 导航文字 |
| `--side-icon` | `#9AA3B5` | 导航图标 |
| `--side-dim` | `#6E7788` | 分组名 / 次要信息 |
| `--side-line` | `rgba(255,255,255,.08)` | 分隔线 / 右边框 |

### 1.5 表面与边框映射（`--fn-*` 实际变量）

| 语义 | 变量 | 浅色值 |
|---|---|---|
| 页面底 | `--fn-bg-page` / `--fn-bg-secondary` | `#F7F8FA` |
| 面板 | `--fn-bg-elevated` / `--fn-surface` | `#FFFFFF` |
| 次级面 | `--fn-bg-subtle` | `#F2F3F6` |
| 边框 | `--fn-border-primary` / `--fn-border` | `#E9EBF0` |
| 强边框 / 输入 | `--fn-border-strong` / `--fn-border-input` | `#DFE2E9` |
| 主文 | `--fn-text-primary` | `#1F2430` |
| 次要文 | `--fn-text-secondary` | `#3C4453` |
| 弱化文 | `--fn-text-tertiary` | `#5B6474` |
| 辅助文 | `--fn-text-quaternary` | `#7A8291` |
| 占位符 | `--fn-text-placeholder` | `#9AA2B1` |
| 品牌文字 | `--fn-text-brand` | `#C53A23` |

---

## 2. 字体与排版

```
--font: -apple-system, BlinkMacSystemFont, "Segoe UI", "Inter", "PingFang SC",
        "Hiragino Sans GB", "Microsoft YaHei", "Source Han Sans SC", sans-serif;
--mono: ui-monospace, "SFMono-Regular", Consolas, "Courier New", monospace;
```

字阶（正文以 13–14px 为基准；数字统一 `font-variant-numeric: tabular-nums`）：

| 规格 | 字号 / 行高 | 用途 |
|---|---|---|
| xs | 12 / 1.4 | 表头、标签、辅助 |
| sm | 12.5 / 1.5 | 密集列表、副标题 |
| base | 13.5 / 1.5 | 正文、表单、按钮 |
| card title | 14 / 1.4，600 | 卡片标题 |
| page title | 19 / 1.3，600 | 页面标题 |
| stat value | 23 / 1.2，600 | 统计数值 |

---

## 3. 间距 / 圆角 / 尺寸

- 间距节奏：4 / 8 / 12 / 16 / 20 / 24 / 32（当前未令牌化，组件按此节奏取值；如要收敛可后续补 `--fn-space-*`）。
- 圆角：`--fn-radius-sm 5`（输入）、`--fn-radius-md 8`（按钮 / 标签）、`--fn-radius-lg 12`（卡片）、`--fn-radius-xl 18`、`--fn-radius-full 9999`（胶囊）。
- 过渡：`fast .12s` / `base .18s` / `slow .28s` / `spring .32s`（cubic-bezier(.34,1.56,.64,1)）。
- 侧栏宽 240px（折叠态仅图标）；顶栏高 56px；内容区各页自定义栅格。
- 控件高度（Ant Design 基准）：small 24 / middle 32 / large 40；列表与分页用 small。

---

## 4. 基础组件

### 4.1 按钮
- 默认：白底、1px `--fn-border-strong`、radius md、高 32；hover 边框加深。
- primary：`--fn-color-brand` 实心 + 白字；hover `--brand-600`、active `--brand-700`。
- danger：`--fn-color-danger` 文字 + 浅红边；ghost：无边框 + `--fn-text-tertiary`。
- 原则：每屏只有一个 primary；列表行内动作用文字链接。

### 4.2 输入 / 选择 / 文本域
- 高 32（large 40）、radius sm、边框 `--fn-border-input`。
- focus：边框 `--fn-color-brand` + `box-shadow: 0 0 0 3px rgba(226,71,46,.13)`（`--fn-border-focus`）。
- 校验失败：`--fn-color-danger`；错误文案 12.5px。
- 只读：底 `--fn-bg-subtle`。

### 4.3 开关 / 复选 / 单选
- switch：开 = `--fn-color-brand`；checkbox / radio：`accent-color: var(--fn-color-brand)`。

### 4.4 状态 pill / Tag
- 药丸形，11.5–12px / 500；五类语义：success / 灰（停用隐藏）/ warning / info / danger。

---

## 5. 复合组件

| 组件 | 规范 | Worker 落点 |
|---|---|---|
| 卡片 | 白底、1px `--fn-border-primary`、radius lg、padding 14–16；禁止卡片套卡片 | 各页 `.card*` / less modules |
| 页头 | 左标题 19px + 副标题 12.5px `--fn-text-quaternary`；右侧操作区，主按钮最右 | 页面级 `.page-head` 约定（逐步统一） |
| 筛选条 | 底 `--fn-bg-subtle`、radius md、padding 10 12、控件高 32 | 页面局部实现，新增页按此收敛 |
| 统计卡 | value 23px 600 tabular；网格 ≥1200 4 列 / 768–1200 2 列 / <768 1 列 | TokenUsage、Experts 概览等 |
| 表格 | 表头 `--fn-bg-subtle` + 11.5px tertiary；数字列右对齐 + tabular；hover `--fn-bg-subtle`；行选中 `--brand-50` | 各列表页（antd Table + 覆盖样式） |
| 分页 | 「共 N 条」+ 页码 + 上 / 下一页（small）；总数 `toLocaleString` | antd Pagination |
| 空状态 | 居中、`--fn-text-quaternary` 12.5px + 一句下一步引导 | 页面 antd Empty / 局部实现 |
| notice / toast | notice 卡片级反馈条（4 语义、radius md）；toast 右上角深底白字 | 页面局部 + antd message |
| modal / drawer | 遮罩 `rgba(15,20,32,.45)`；白底 radius lg；底部右对齐操作区 | antd Modal / Drawer |
| 状态胶囊 | 顶栏全局状态（更新、连接等），浅底 + 边框，告警变体 warning | Header 区域组件 |

---

## 6. 图标系统

- 统一 Lucide 线性图标，16px 基准、`strokeWidth: 1.8`、圆头圆角、`currentColor`。
- 深色 rail 上图标随文字变白；选中项整体反白。
- 资源：功能入口禁止 emoji；Logo / 吉祥物等位图与 SVG 使用 §1.1 品牌 ramp（主标记 `#E2472E`，浅色变体 `#FDF1EE/#F5C0B4/#FADED6`）。

---

## 7. 应用外壳

### 7.1 结构
```
.app-shell (flex, 100vh)
├── .sidebar (240px, --side-bg 恒深色)
│   ├── .brand      品牌名称（白字 16/700）
│   ├── .nav        分组（.grp 标题 --side-dim + 导航项：图标 + 文字 --side-text）
│   └── .side-foot  账号头像 + 姓名 + 角色（AvatarDropdown, --side-text）
└── .app-right (flex column)
    ├── .header (56px, 白底 / 暗色画布)   面包屑 / 全局操作 / 状态胶囊
    └── .main (flex 1, 可滚动)
        ├── classic：内容区 +（Chat 页）历史 rail
        └── minimal：导航 + 记录 / 设置面板同列
```

### 7.2 两种布局模式
- **classic**：左侧深色导航 + 内容区；Chat 可再开右侧历史 rail（三栏）。
- **minimal**：单列导航 + 记录 / 设置面板切换；无聊天历史 toggle。
- 模式持久化于 `localStorage["ydsz:layout-mode"]`，默认 `minimal`。

### 7.3 响应式
| 断点 | 布局 |
|---|---|
| ≥1200px | 多列栅格，侧栏完整 |
| 768–1200px | 堆叠，统计卡 2 列 |
| <768px | 侧栏抽屉化（固定 overlay），顶栏紧凑，内容 12px 边距 |

### 7.4 全屏页
`/chat`、`/workbench/*`、`/market`、`/remote-desktop/*` 不铺内容区内边距，由页面自管三栏 / 多栏。

---

## 8. 主题机制

- 两套令牌源：`themePalettes.ts`（调色板定义 + Ant Design `colorPrimary` 等明暗令牌）与 `theme-vars.css`（CSS 变量）。
- 调色板变更只需在 `themePalettes.ts` 增删并同步 `VALID_PALETTES`、`PALETTE_SWATCH`、`ANTD_BRAND_TOKENS`；语言包补 `header.palette.<key>`（zh + en）。
- 旧存储迁移在 `appearanceStorage.ts` 的 `PALETTE_ALIASES` 集中声明（当前：`yuanbao → ember`）。
- 预启动脚本（`index.html`）保证首帧无主题闪烁，沿用存储结构与键名。

## 9. 兼容策略与实施清单

1. **新增页面**：只允许使用 `--fn-*` 令牌；复用第 4 / 5 节组件规范；禁止私有色值与私有圆角。
2. **存量改造**：按页推进，先替换色值来源（var 化），再统一类名与结构；不改路由、权限码与接口契约。
3. **验证**：`cd dashboard && npx tsc -b`、`npx vitest run`；涉及产物时重生 `src/ydsz/dashboard/`。
4. **验收重点**：明暗两种主题 × 两种布局模式下，rail / 页头 / 内容区对比正常；无深底深字、无硬编码旧灰阶。
