# Changelog

本文件记录 `ydsz-browser` 的版本变更。

格式参考 [Keep a Changelog](https://keepachangelog.com/zh-CN/1.1.0/)，
版本号遵循 [语义化版本](https://semver.org/lang/zh-CN/)。

## [Unreleased]

## [1.0.1] - 2026-12-21

同步上游 [`octop-browser` v1.0.1](https://github.com/TencentCloud/octop-browser/releases/tag/v1.0.1)
（2026-12-01）的全部变更，并保留本项目的改名适配
（`ydsz_browser` / `YdszBrowserSettings` / `.ydsz-browser` 状态目录 / `ydsz-browser` CLI）。

### 新增

- **截图增强**：支持 JPEG 格式与质量参数、`return_base64` 多模态返回、有界超时并在
  隐藏标签页卡死时自动 `bringToFront` 重试一次；元数据新增 `mime_type`。
- **交互稳定性**：点击新增遮挡检测与自动滚动重定位；填充改用 JS 快速全选清空；
  按键补全方向键 / 空格 / Enter 键码。
- **导航**：缺少加载事件时不再空等。
- **CDP 客户端**：新增连接状态、崩溃标记与对话框守卫（`DialogGuard`），
  会话可配置 `auto_handle_dialogs=True`。
- **v2 引擎能力**：批量执行（`actions/batch.py`）、StorageState 导入导出与登录墙检测
  （`auth.py`）、调试收集器（`cdp/debug.py`）、WAL 意图账本（`cdp/intent_wal.py`）、
  页面稳定等待器（`cdp/settle.py`）、VOM 追踪（`dom/vom.py`）。
- **ref 缓存升级**：`RefEntry` 携带 `backendNodeId`，元素截图优先按 backend node
  定位，减少 DOM 节点失效带来的偏差。
- **profile 端口分配跨进程加锁**（`.ydsz-browser-profiles.lock`）。

### 修复

- Linux arm64 识别不了 Playwright 已下载的 Chromium：补齐 `chrome-linux-arm64/` 布局，
  并按 `chrome-linux*` / `chrome-win*` / `chrome-mac*` 目录名通配探测未来新布局，
  避免二进制已落盘仍反复重下。
- 修复超长行与类型注解导致的 lint / 类型检查失败；`vom.py` 加入 ruff 行宽例外。
- profile 删除 / 回收在 CDP 默认端口被占用时改用临时空闲端口，测试更稳。
- Windows 下 mypy 对 POSIX-only API（`fcntl`、asyncio unix socket）误报：新增
  mypy override，运行时行为不变。

### 变更

- 对齐 Ydsz：引入 `develop` 集成分支策略；禁止直推 `main`/`develop`；发版后由
  `sync-main-to-develop.yml` 同步；新增 `/publish` skill（发版同步 CHANGELOG / README）。
- CLI 帮助改进：新增 `--version`、顶层使用示例与子命令帮助提示。
- build-system `hatchling` 上限同步为 `<1.33`。
- `mcp` 上限维持 `>=1.9,<2`（上游已放宽至 `<3`）：本工作区 `langchain-mcp-adapters`
  仍要求 `mcp<2`，不做单方面升级。
- 包元数据 Homepage / Repository 指向上游仓库，去掉不存在的 `TencentCloud/ydsz-browser`
  地址。


## [1.0.0] - 2026-09-24

`ydsz-browser` 的首个正式版本：一个面向 Agent 的浏览器自动化工具，直连
**Chrome DevTools Protocol（CDP）**，不经 Playwright 中间层，因此元素定位基于
实时 DOM 引用（ref），点击更准、token 开销更低、登录态可长期保持。

### 核心能力

**CDP 直连架构**
- 启动真实 Chromium 并直接通过 CDP 通信，去掉中间层，动作语义与浏览器行为一致。
- 按 profile 复用浏览器进程与端口，跨命令自动重新接入同一标签页。

**DOM 四档粒度**
- `minimal` / `interactive` / `structured` / `full` 四个级别，按需取用。
- Agent 常用 `interactive` 只取可交互元素并返回稳定 ref，显著降低 token 消耗；
  `structured` 输出 JSON 供脚本消费。

**浏览器动作**
- 导航：`navigate` · `go_back` · `go_forward` · `reload`
- 交互：`click` · `type` · `fill` · `select` · `hover` · `press` · `scroll`
- 观察：`dom_tree` · `screenshot` · `eval_js` · `wait`
- 标签页：`new_tab` · `switch_tab` · `close_tab` · `list_tabs`
- 会话：`close_session`（默认仅断开连接，`kill=True` 同时结束浏览器进程）
- 元素既可用 ref 定位，也可用 CSS selector 定位。

**登录态持久化**
- 命名 profile 各自拥有独立的 Chrome user-data-dir，登录一次即可长期复用。
- profile 与 CDP 端口的映射持久化在磁盘，进程重启后仍能对应。

**录制与回放**
- `record start/stop` 录制真实浏览过程，自动把原始事件归纳为语义化步骤。
- `record generate-steps` 导出可复用步骤，`record generate-skill` 生成 Agent Skill 草稿。
- `replay run` 回放录制，支持 `--input` 注入参数实现参数化重放。
- 三档隐私模式（`--privacy`）：默认对密码、token、密钥等敏感字段自动脱敏，
  录制产物中不落明文；事件文件以 `600` 权限写入。

**MCP 服务**
- 通过 stdio 提供 MCP 协议，兼容主流 Agent 客户端。
- 每个动作对应一个独立工具（`browser_navigate`、`browser_click`、
  `browser_dom_tree`、`browser_close_session` 等），参数与 Python API 一致。

**CLI 与 Python API**
- `ydsz-browser` 命令覆盖全部动作，适合脚本与手工调试。
- Python 侧提供 `BrowserSession`（持久会话）与 `browser_tool`（单次无状态调用）
  两种入口，统一返回 `ToolResult`（`success` / `content` / `error` / `metrics` / `metadata`）。
- `YdszBrowserSettings` 集中管理配置，17 个 `BROWSER_USE_*` 环境变量均可覆盖默认值。
- 钩子机制（`before_action` / `after_action` / `action_error`）便于接入日志与观测。

**浏览器自动安装**
- `install-browser` 自动下载并校验受管 Chromium，无需预装浏览器。
- 提供流式安装事件，便于外部展示进度。

[Unreleased]: https://github.com/TencentCloud/ydsz-browser/compare/v1.0.0...HEAD
[1.0.0]: https://github.com/TencentCloud/ydsz-browser/releases/tag/v1.0.0
