# 窗口外壳（Window Chrome）设计规格

> 范围：桌面壳最外层（窗口几何 / 托盘 / 无边框拖拽 / 文件拖放）、PWA 与启动加载态。不含页面内部布局（见 stage1/2）。
> 落地：`desktop/src/`（Wails v3 壳）、`dashboard/index.html`（启动 splash + 预启动主题）、`dashboard/public/`（PWA 资源）。

## 1. 平台矩阵

| 平台 | 窗口 | 背景 |
|---|---|---|
| Windows 10/11 | Wails v3 Frameless，自绘控制 | 画布主题（浅 `#F7F8FA` / 暗 `#0E0E0E`） |
| macOS | Frameless + 系统红绿灯保留区 | 同上 |
| Linux | Frameless（ decoration 视发行版） | 同上 |

- 主窗口初始 1200×800，居中、正常态启动；设置窗独立小窗（frameless）。
- 托盘：`desktop/src/assets/tray-icon.png`（品牌暖红），菜单含打开主窗口 / 设置 / 退出；关闭语义 = 退出应用。
- 单实例：重复启动复用既有窗口（`dock_reopen.go`）。
- 绿色便携包：`desktop/portable/` 打包运行时，数据目录 `~/.ydsz-worker`（或 `YDSZ_HOME`）。

## 2. 自绘外壳规格

- 无边框由壳注入拖拽层（`dragOverlayJS`）：顶部标题区可拖动，双击切换最大化 / 还原；控件区 `no-drag`。
- 窗口控制：最小化 / 最大化·还原 / 关闭，hit area 紧凑，hover `--fn-bg-subtle`，关闭 hover danger。
- 文件拖放：壳注入 `fileDropJS`，拖入文件按聊天附件处理。
- 品牌令牌（壳内加载页 / 桌面页脚）统一取 `#E2472E`；桌面壳 `--brand` 变量位于 `desktop/src/assets/index.html`。

## 3. 启动加载（Splash）

- `dashboard/index.html` 首屏为 spinner ring：轨道 `rgba(226,71,46,.18)`、旋转弧 `#E2472E`；暗色 `#F08A72` 系。
- 内联 `ydsz-boot-theme` 脚本在首帧前解析 `localStorage["theme"]` 并写 `data-theme`，避免主题闪烁；支持 system/light/dark 与旧值迁移。
- 桌面壳另有独立加载页（`desktop/src/assets/index.html`），文案「云顶数字工作台」，品牌色一致。

## 4. PWA / 离线

- `manifest.json` + `pwa-192/512.png`（暖红标记）；service worker 预缓存 100+ 条目。
- 离线页 `dashboard/public/offline.html`：标题与按钮使用品牌暖红（light `#E2472E` / hover `#C53A23`）。
- 收藏图标：`favicon.ico`、`apple-touch-icon.png`、`ydsz-favico.svg` 均为暖红版本。

## 5. 验收清单

- Win / macOS / Linux：拖拽、双击最大化、三键、贴靠正常；最大化态控件不贴边。
- 浏览器直开（非壳）不出现自绘控制。
- 明 / 暗主题下 splash ring 与品牌色正确；PWA 安装图标为暖红。
- 断网 → 离线页品牌色正确；恢复后自动重试。
