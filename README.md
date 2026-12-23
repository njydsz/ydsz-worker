<h1 align="center">Ydsz Worker（云顶数字工作台）</h1>

<p align="center">
  <strong>会思考，能干活，陪企业成长的智能伙伴</strong>
</p>

<p align="center">
  <a href="https://www.python.org/downloads/"><img alt="Python 3.12+" src="https://img.shields.io/badge/python-3.12%2B-blue?logo=python&logoColor=white" /></a>
  <a href="LICENSE"><img alt="License: MIT" src="https://img.shields.io/badge/license-MIT-green" /></a>
  <a href="pyproject.toml"><img alt="Version 0.5.261223" src="https://img.shields.io/badge/version-0.5.261223-7b61ff?style=flat-square" /></a>
  <a href="https://pypi.org/project/ydsz-worker/"><img src="https://img.shields.io/pypi/v/ydsz-worker" alt="PyPI" /></a>
  <a href="https://github.com/astral-sh/ruff"><img alt="Code Style: Ruff" src="https://img.shields.io/badge/code%20style-ruff-000000?logo=ruff&logoColor=white" /></a>
</p>

> 文档基线：撰写时的当前工作区代码（含最新提交 `3b5910e` 及后续未提交改动），包版本 `0.5.261223`，数据库最高迁移版本 `032`。本文以源码和实测命令为准；部分专题文档（如 `docs/api.md`、`docs/acp.md`、产品需求文档）仍保留滞后表述，差异已在对应章节和文末说明。

## 目录

- [项目简介](#project-intro)
- [技术栈与本地子包](#tech-stack)
- [核心能力](#capabilities)
- [界面预览](#ui-gallery)
- [快速开始](#quick-start)
- [Docker 与 Kubernetes 部署](#deployment)
- [桌面客户端](#desktop-client)
- [Web 控制台与 API](#web-and-api)
- [CLI 速查](#cli-reference)
- [配置与数据目录](#configuration)
- [架构与项目结构](#architecture)
- [二次开发与测试](#development)
- [安全与隐私](#security-privacy)
- [当前状态与路线图](#roadmap)
- [文档导航与许可证](#docs-and-license)

<a id="project-intro"></a>

## 项目简介

**Ydsz Worker（云顶数字工作台）** 是一个开源自托管的企业级 AI 助手平台，面向多用户、多专家（Agent）协作场景。它在**单个 Python 进程**内同时交付 FastAPI 后端、React Web 控制台、Click 命令行工具、IM 渠道网关（Gateway）和定时任务调度（Cron），不依赖外部消息队列；控制面数据默认保存在本地 SQLite（WAL），也可切换为 PostgreSQL。

核心设计思路是“对话即入口，配置即能力”：用户可以通过 Web 控制台、IM 软件或 IDE（ACP 协议）与专家对话，让专家调用知识库、连接器、浏览器、终端、远程桌面和外部编程智能体完成实际工作。专家配置、技能包、知识库和插件可以在部署内共享或通过统一市场分发。

**数据与隐私边界**：账号、聊天记录、配置、工作区文件和凭据保存在部署者自己的数据库与数据目录中；但当模型供应商配置为远端服务（如 OpenAI、Anthropic、DeepSeek、阿里云百炼等）时，对话上下文和工具结果会发送至相应的模型服务。只有选择本地模型推理（如 Ollama 或本地 ONNX 向量模型）时，模型推理数据才完全留在本机。

典型场景：

- **企业智能问答与客服**：接入企业微信、飞书、钉钉，结合私有知识库（RAG + 知识图谱）和人工审批完成内部支持或外部应答。
- **办公与运维自动化**：通过 Cron 定时生成日报周报、运行浏览器任务、执行受护栏约束的 Shell 命令，并推送结果到 IM。
- **研发协同**：通过 ACP 让 IDE 直接调用平台内的专家，或让平台把编码任务委派给 OpenCode、Claude Code、Codex 等外部编程智能体。
- **跨实例与远程办公**：通过 Bridge 连接多台 Ydsz Worker 实例共享专家协作，或从浏览器远程查看桌面、操作终端与浏览器。

<a id="tech-stack"></a>

## 技术栈与本地子包

| 层级 | 技术选型 |
|------|----------|
| 语言与运行时 | Python `>=3.12`（源码开发推荐 3.12）、asyncio |
| Web 框架与接口 | FastAPI + uvicorn，REST + SSE + WebSocket，Scalar API 文档（默认关闭） |
| 智能体运行时 | LangGraph / Deep Agents（经由 `ydsz-harness` 封装） |
| 控制面数据库 | SQLite（WAL，默认）或 PostgreSQL（`psycopg` / `psycopg_pool`），启动自动迁移 |
| 记忆系统 | `ydsz-memory`（SQLite 全文/向量检索或 PostgreSQL `agent_<id>` schema 隔离） |
| 任务调度 | APScheduler；多副本部署下定时任务与 IM 通过数据库租约实现单副本执行 |
| 外部协议 | MCP（Model Context Protocol）、ACP（Agent Client Protocol，stdio JSON-RPC）、OAuth2/OIDC/LDAP |
| CLI | Click + Rich + questionary |
| 前端 | React 18 + TypeScript ~5.8 + Vite ^6.3 + Ant Design 5 + react-router-dom 7 + i18next + PWA |
| 桌面客户端 | Go 1.25+ + Wails v3（`v3.0.0-beta.13`）+ 内嵌便携 Python 运行时 |
| 代码质量 | hatchling、ruff、mypy、pytest（pytest-xdist、pytest-asyncio、pytest-testmon） |

仓库内包含四个本地 Python 子包，通过 `pyproject.toml` 的 `[tool.uv.sources]` 以可编辑（editable）方式引用：

| 子包目录 | 包名与版本 | 职责 |
|----------|-----------|------|
| `harness/` | `ydsz-harness` `1.0.16` | 模型预设与路由、工具执行、技能加载、对话检查点、沙箱执行 |
| `gateway/` | `ydsz-gateway` `1.0.8` | 多平台 IM 渠道桥接与统一消息抽象 |
| `memory/` | `ydsz-memory` `1.0.9` | 分层记忆存储、全文检索与召回维护 |
| `browser/` | `ydsz-browser` `1.0.1` | 基于 CDP 的轻量浏览器自动化（要求 Python `>=3.11`） |

<a id="capabilities"></a>

## 核心能力

### 1. 多模型接入与媒体生成

- 内置 **43 个模型供应商预设**（`load_provider_presets()` 实测），覆盖 OpenAI / OpenAI Codex（OAuth）、Anthropic、Google Gemini、DeepSeek、OpenRouter、Groq、Ollama、Kimi、MiniMax、智谱、阿里云百炼（DashScope）、火山方舟、腾讯云模型套餐、硅基流动以及本地 ONNX 向量模型等，同时支持自定义 OpenAI 兼容供应商。
- 支持全局默认模型与按专家指定模型；通过 `ydsz-worker models` / `ydsz-worker provider` 管理。
- 支持火山方舟 Seedream / Seedance 图片与视频生成能力。

### 2. 专家体系、MBTI 人格与多专家协同

- **多专家隔离**：每个专家拥有独立的工作区、模型/供应商配置、渠道绑定、定时任务、技能与记忆。Web、IM、Cron 三个入口共享同一套专家执行逻辑。
- **专家模板与人格**：内置专家目录 `src/ydsz/infra/agents/experts/library/` 中有 35 个目录、**34 个带 `manifest.json` 的内置专家模板**；提供 **16 种 MBTI 人格模板**（含人格测试入口）及自定义 System Prompt。
- **子代理（Subagent）资源池**：`src/ydsz/infra/agents/subagents/library/en` 下 217 个 Markdown 定义、`zh` 下 272 个 Markdown 定义（按分类子目录组织），可按分类引入专家。
- **专家共享与授权**：专家可发布到部署内共享，并支持按用户组授权访问。
- **专家团队 AgentTeams（Beta）**：`agents.kind=team` 的专家团队由一个主持人专家加**至少 2 个普通专家成员**组成；成员可同时加入多个团队，团队不能嵌套团队。主持人异步派工并汇总结果，成员检查点 ID 为 `<主持人thread_id>~<成员id>`，团队房间复用主持人 thread。详见 [docs/expert-teams.md](docs/expert-teams.md)。
- **工作区后端可插拔**（12 种可解析 kind，区别于控制面数据库）：`filesystem`、`shell`、`postgres`、`docker`、`cos`、`s3`、`oss`、`obs`、`tos`、`custom`（S3 兼容）、`opensandbox`、`cubesandbox`、`e2b_compat`。

### 3. 对话体验、版本历史与工作区版本控制

- Web 聊天默认启用，支持流式输出（SSE / WebSocket）、附件上传（放入工作区 `inbound/`）、工具调用过程展示、多轮检查点与回退。
- 支持按轮回退文件检查点与回合续跑（`resume_turn`）；支持工作区 Git 面板查看变更。
- 支持会话只读分享链接（自动脱敏）和运行中智能体的生命周期管理。
- 当前工作区还支持将 ACP 会话模式（如 `plan`、`bypassPermissions`，以 `GET /api/acp/session-modes` 返回的可选项为准）传递到聊天轮次。

### 4. IM 渠道、网关与自动化任务

内置 `ydsz-gateway` 定义 **12 种 `ChannelKind`**：

| 标识 | 平台 | 说明 |
|------|------|------|
| `feishu` | 飞书 | App ID / App Secret；支持扫码创建应用（`channel feishu-setup`）、审批/提问原生卡片 |
| `dingtalk` | 钉钉 | App Key / App Secret |
| `wecom` | 企业微信 | 企业微信应用或智能机器人接入，支持扫码绑定（`channel bind`） |
| `weixin` | 微信 | 扫码绑定 / 账号凭据 |
| `qq` | QQ 机器人 | Bot AppID 等凭据，支持扫码绑定 |
| `telegram` | Telegram | Bot Token |
| `discord` | Discord | Bot Token（需开启 Message Content Intent），另见 [docs/discord-channel.md](docs/discord-channel.md) |
| `slack` | Slack | Bot / App-Level Token |
| `whatsapp` | WhatsApp | Cloud API、WAHA 或 Evolution 接入方式 |
| `yuanbao` | 腾讯元宝 | 元宝渠道接入 |
| `xiaoyi` | 小艺 | 华为小艺渠道接入 |
| `mqtt` | MQTT | 基于 MQTT Broker 的消息接入 |

- 除上述内置渠道外，还支持通过插件扩展渠道类型（见 [docs/plugin-channels.md](docs/plugin-channels.md)）。
- 飞书、钉钉、企微、QQ、Telegram 等渠道支持原生工具审批（HITL）或提问卡片，高风险工具可在 IM 内直接确认。
- **Cron 定时任务**：基于 APScheduler，支持自然语言或 Cron 表达式创建任务、立即执行（`cron run-now`）；多渠道统一进入进程内消息处理流水线。

### 5. 长期记忆

- 新专家的记忆、`.env` 与认证文件存放在工作区的 `.ydsz/` 子目录下（如 `{workspace}/.ydsz/memory.sqlite`）；旧专家兼容原有路径（`.env`、`.ydsz-auth`）。
- 当控制面使用 PostgreSQL 时，专家记忆默认可复用同一 DSN，按 `agent_<id>` PG schema 隔离；也可在专家配置中设置 `memory.backend.type=sqlite` 强制使用文件记忆。**系统不提供从 SQLite 文件记忆到 PostgreSQL 记忆的自动数据搬迁**。
- 运维维护命令：`ydsz-worker memory list` 查看符合条件的运行中专家，`ydsz-worker memory slim`（含 `--all`）在备份后精简记忆库，详见 [docs/memory-slim.md](docs/memory-slim.md)。

### 6. 知识库与知识图谱

知识库为**可选能力，默认关闭**（系统设置键 `knowledge_bases_enabled`，存于数据库设置表并在管理后台维护，而非 `config.json` 顶层键）。启用前必须配置并通过前置检查的 Embedding 模型（本地 ONNX 或远程模型），OCR、重排序（Rerank）和知识图谱为独立配置项。

- **RAG 检索**：向量检索与关键词检索 RRF 融合、Rerank 重排、答案引用溯源、图谱扩展检索；支持文档上传、网页与纯文本入库、分块管理与命中测试，以及部署内共享和用户组授权。
- **本地可选依赖**（`pyproject.toml` extras）：
  - `local-embedding`：安装 `fastembed` 与 `huggingface_hub`，用于本地 ONNX 向量模型。
  - `knowledge-ocr`：安装 `rapidocr`、`onnxruntime`、`pymupdf`、`shapely`，用于扫描件/图片文字识别。
  - 注：`playwright` 和 `pillow` 已是核心依赖，`browser` / `desktop` extras 主要为向后兼容保留。
- **知识图谱已在 HTTP 层完整挂载**（当前代码实测 OpenAPI 包含以下路径；旧版 README 与 `docs/api.md` 中“HTTP 端点待补齐”的描述已过时）：
  - `GET /api/knowledge-bases/graph-options`、`GET /api/knowledge-bases/rerank-options`
  - `GET`、`DELETE /api/knowledge-bases/{kb_id}/graph`
  - `POST /api/knowledge-bases/{kb_id}/graph/build`
  - `GET /api/knowledge-bases/{kb_id}/graph/entity`
- 开启图谱能力（`graph_enabled`）还需配置 `graph_provider_id` 和 `graph_model`；图存储支持 PostgreSQL 图后端。
- 使用 PostgreSQL 向量/图谱能力时，`vector` 扩展属于**实例运维初始化职责**（可参考 `deploy/docker/postgres/init-vector.sql` 执行 `CREATE EXTENSION IF NOT EXISTS vector`），应用迁移不会自动在业务库上创建该扩展。

### 7. 连接器、MCP 与技能生态

- **内置连接器**：目录 `src/ydsz/infra/connectors/catalog.json` 包含 **53 种连接器 `kind`**，覆盖腾讯文档、腾讯会议、Notion、滴答清单、飞书、企微、Agent Mail、Obsidian、Dify、OpenAlex 等；名称与描述支持中英文本地化。详见 [docs/connectors.md](docs/connectors.md)。
- **MCP 接入模式**：53 个内置条目的 mode 分布为 `gateway: 21`、`remote: 17`、`internal: 14`、`stdio: 1`；鉴权支持 OAuth2、API Key、Personal Token、自定义字段、IMAP 授权码等。除内置目录外，还支持在控制台添加**自定义 MCP Server**。
- **技能与技能包**：
  - 宿主内置技能目录有 3 个：`office-documents`、`open-computer-use`、`skill-manager`；`ydsz-harness` 另内置运行时技能库。
  - 技能包支持目录树文件管理、ZIP 导入导出、SkillHub 拉取、包内技能安装到专家，以及 `allow_download` 开关。
  - 共享与权限：支持 `shared` / `visibility` / `group_ids` 可见性与用户组授权（未授权用户不可见或不可写）；安装策略 `copy_policy` 支持 `snapshot`（快照）、`lock`（锁定引用）、`deny`（禁止复制）。当前代码可通过 `tests/unit/skills/test_copy_policy.py` 与 `tests/integration/test_skill_packages_api.py` 验证。
- **统一市场（Marketplace）**：Web 路由 `/market`、API `/api/market` 已支持 `skill`、`expert`、`plugin`、`connector` **四类资源**的检索、浏览、详情与安装。旧 README 中“插件市场尚未实现”的说法已不再准确。

### 8. 插件、主题与插件前端应用

- 内置插件种子目录 `src/ydsz/infra/agents/plugins/bundled/` 有 **39 个插件目录**：初始化时播种，默认处于全局关闭状态，按需启用。
- 仓库根目录 `plugins/` 另有 **9 个示例插件**（如 `demo-toolkit`、`code-review-skill`、`meeting-minutes-skill`、`demo-ui-card` 等）。
- 插件可贡献工具、技能、渠道和前端页面；插件前端应用挂载在 `/apps/:pluginId/:appId`。
- 支持主题包上传与跨副本主题同步。

### 9. Bridge 跨实例协同

- 支持将当前 Ydsz Worker 连接到另一台 Ydsz Worker 实例（`/bridge` 页面与 `ydsz-worker bridge` 命令，包含 `create`、`connect`、`probe`、`agents` 等子命令）。
- 连接后可浏览对端专家并发起跨实例协作；Bridge 代理中间件位于 JWT 认证内侧，实时通道使用 `/api/bridge/ws` 及 `/api/bridge/connections/{connection_id}/browser-stream/ws`。详见 [docs/bridge.md](docs/bridge.md)。

### 10. ACP（Agent Client Protocol）双向集成

ACP 协议传输为 **stdio JSON-RPC**（平台不提供 HTTP ACP 协议服务端点，但提供 HTTP 的 Runner 管理 API）。详见 [docs/acp.md](docs/acp.md)（注意：该文档目前只列了 7 个 Runner，代码实际合并后有 10 个）。

1. **入站（外部 IDE 使用本平台的专家）**：
   ```bash
   ydsz-worker acp --agent main
   ```
   启动独立的 `YdszServer` 并以 stdio ACP 服务端形式运行，可接入 Zed 等支持 ACP 的客户端。
2. **出站（本平台委派任务给外部编程智能体）**：
   - Runner 配置按用户全局存储（键 `acp_runners:user:{id}`），在 `/acp` 页面管理。
   - 在具体专家上开启 `tool_enabled`（启用 `acp_runner` 工具）后，即可在对话中委派任务；平台支持处理外部智能体发起的权限请求。
   - 当前代码合并后的 **10 个内置 Runner**：`opencode`、`codebuddy`、`claude_code`、`codex`、`kimi_code`、`cursor_cli`、`pi`、`qwen_code`、`antigravity`、`deepseek_harness`。
   - 另支持 ACP Host 探测/安装、受管 ACP 代理专家（受管生命周期逻辑见 `src/ydsz/infra/agents/manager.py`）以及会话模式传递（`session_mode`）。

### 11. 工作台、浏览器、远程桌面与 Computer Use

- **工作台（Workbench，`/workbench`）**：在浏览器内使用交互式终端（WebSocket `/api/agents/{agent_id}/terminal/ws`）和远程浏览器（`/api/browser-stream/ws`）；支持 AI 辅助命令执行与网页自动化。Playwright 已内置，Chromium 浏览器二进制可在仪表盘按需下载，或通过安装脚本 `--extras browser` 安装。
- **远程桌面（`/remote-desktop`）**：通过 `/api/desktop-stream/ws` 查看宿主屏幕并发送键鼠输入（可用性取决于宿主机图形会话与平台权限），支持按需安装隔离桌面环境。
- **Computer Use**：提供 `/api/computer-use/*` 接口与按专家开关，配合内置技能 `open-computer-use` 实现屏幕理解与键鼠操作。

### 12. 移动端能力边界与 Tailscale 组网

- **移动端现状**：当前交付的是响应式 Web 控制台与 PWA 能力，**仓库并未交付原生 iOS / Android App**。旧文档中“移动端内测中”的说法没有对应的本仓库交付物支撑。
- 代码保留了 `/api/mobile/*` 与相关 WebSocket（`/api/mobile-stream/ws`、`/api/mobile/adb/shell/ws`），但**仅当** `capabilities.mobile.enabled=true`（默认 `false`）时才挂载，且当前仓库已移除内置移动端宿主探针实现，需外部宿主实现配合，普通部署无需开启。
- **Tailscale**：管理员可选启用 Tailscale 插件与 `/api/tailscale/*` 接口，将服务安全接入 Tailscale 虚拟局域网（对应迁移 `031_tailscale_runtime_lease`）。

### 13. 账号、认证与企业级安全

- **本地账号**：密码使用 Argon2id 哈希；密码策略要求**至少 8 位、同时包含字母和数字**，并拒绝常见弱密码（denylist）。登录连续失败默认 **5 次锁定 900 秒**；JWT 默认有效期 `86400` 秒。
- **多用户与权限**：JWT 多用户隔离，区分管理员与普通用户；支持**用户组资源授权**，覆盖专家、知识库、连接器、模型、存储、插件、Bridge、技能包 8 类资源的可见与可用范围。
- **企业 SSO**：
  - OIDC（`auth_oidc`）与 OAuth（`auth_oauth`，支持 `feishu`、`dingtalk`、`wecom` 类型）。
  - LDAP（`auth_ldap`），详见 [docs/ldap.md](docs/ldap.md)。
  - 支持邀请注册（可指定默认专家/模板）与设备凭证。
- **MFA 与登录验证码**：支持 TOTP、WebAuthn / Passkey 和恢复码；登录验证码支持 `slider`（默认，仅作用于仪表盘）、`turnstile`、`hcaptcha`、`recaptcha-v3`、`tencent`、`geetest-v4` 等。
- **运行期防护**：工具调用人工审批（HITL）、Shell 命令黑白名单护栏（`~/.ydsz-worker/security/tool_guard/`）、PII 脱敏、SSRF 防护（`YDSZ_SSRF_ALLOWLIST`、`YDSZ_SSRF_ALLOW_HTTP`），以及后端密钥字段脱敏工具（`secret_fields.py`）。

### 14. 备份恢复、用量分析与可观测性

- **本地备份**：支持手动备份（`ydsz-worker backup create`）、恢复（`backup restore`）和自动备份状态与单次执行（`backup auto`），默认归档在 `~/.ydsz-worker/backups/`。跨版本升级前建议先执行备份。
- **远程备份**：代码实际实现（`_IMPLEMENTED_REMOTE_KINDS`）的目标为 **WebDAV、腾讯云 COS、AWS S3** 三类。启用 `remote_enabled` 时必须配置有效的整数 `remote_backend_id` 指向已配置的存储后端。`dropbox` 虽出现在注册表工厂中，但未列入已实现集合（调用会报 `not implemented yet`），**请勿将 Dropbox 视为可用远程备份目标**。
- **用量分析**：`/token-usage` 页面提供总览、趋势、日历热力图、用量台账、会话与工具延迟、上下文健康度等统计。
- **外部可观测**：支持 Langfuse 追踪（管理员在仪表盘设置中开关，或设置 SDK 级开关 `LANGFUSE_TRACING_ENABLED=false` 关闭）和腾讯云 CLS 日志追踪（`ydsz-worker cls` 命令组）。

<a id="ui-gallery"></a>

## 界面预览

以下截图取自本地真实运行的实例（非设计稿拼图），展示了真实的专家与专家团队、技能包、内置连接器目录、模型配置与知识库向量模型设置：

<table>
  <tr>
    <td width="50%">
      <b>对话工作台</b>（<code>/chat</code>）<br/>
      真实会话中的深度思考折叠、Markdown 排版、Token 用量统计与专家/团队快捷切换。<br/><br/>
      <img src="docs/assets/screenshots/chat.png" alt="对话工作台界面" width="100%" />
    </td>
    <td width="50%">
      <b>专家团管理</b>（<code>/experts</code>）<br/>
      专家卡片视图、运行状态开关、专属头像与描述，支持从内置模板一键新建。<br/><br/>
      <img src="docs/assets/screenshots/experts.png" alt="专家团管理界面" width="100%" />
    </td>
  </tr>
  <tr>
    <td width="50%">
      <b>专家团队（Beta）</b>（<code>/experts</code> → 我的团队）<br/>
      主持人 + 多成员专家团队卡片，展示团队内成员头像组合与一键对话入口。<br/><br/>
      <img src="docs/assets/screenshots/teams.png" alt="专家团队列表界面" width="100%" />
    </td>
    <td width="50%">
      <b>团队会话与成员指令路由</b><br/>
      进入团队会话后，按成员专家提供的快速开始指令（如 @PRD撰写专家）一键发起协同任务。<br/><br/>
      <img src="docs/assets/screenshots/team-chat.png" alt="团队会话快捷指令界面" width="100%" />
    </td>
  </tr>
  <tr>
    <td width="50%">
      <b>技能包管理</b>（<code>/skill-packages</code>）<br/>
      左侧管理多个技能包及其技能数量，右侧按包浏览具体技能卡片，支持导入导出与包市场。<br/><br/>
      <img src="docs/assets/screenshots/skill-packages.png" alt="技能包管理界面" width="100%" />
    </td>
    <td width="50%">
      <b>内置连接器目录</b>（<code>/connectors</code>）<br/>
      53 种内置连接器以分类图标卡片呈现，覆盖办公协作、资讯阅读、邮箱、出行与专业工具。<br/><br/>
      <img src="docs/assets/screenshots/connectors.png" alt="内置连接器目录界面" width="100%" />
    </td>
  </tr>
  <tr>
    <td width="50%">
      <b>模型配置</b>（<code>/admin/models</code>）<br/>
      可用模型池展示推理/多模态/上下文长度标签，下方按预置提供商快速添加云端或本地模型。<br/><br/>
      <img src="docs/assets/screenshots/models.png" alt="模型配置界面" width="100%" />
    </td>
    <td width="50%">
      <b>知识库与向量模型设置</b>（<code>/knowledge-bases</code>）<br/>
      抽屉式配置本地 ONNX 或在线 Embedding 向量模型、运行时依赖自动安装提示与图片/扫描件 OCR。<br/><br/>
      <img src="docs/assets/screenshots/knowledge-base-settings.png" alt="知识库向量模型设置界面" width="100%" />
    </td>
  </tr>
</table>

> 说明：知识库页面在未满足向量模型运行依赖（如未安装本地 ONNX 运行时组件）时显示启用引导页；上图打开的是右上角“知识库设置”抽屉，展示已下载本地模型与 OCR 的真实配置状态。

<a id="quick-start"></a>

## 快速开始

### 前置要求

- 操作系统：Linux、macOS、Windows（支持前台运行、Docker 部署或注册系统服务；桌面 GUI 另有 Wails 客户端）。
- 使用 PyPI / uv 安装时无需预装特定版本 Python（脚本或 uv 可自动准备 Python 3.12）；源码开发要求 **Python 3.12+** 与 **uv**，前端构建推荐 **Node 20 + npm 10**（与 `mise.toml` 一致）。
- 硬件建议：多核 CPU、至少数 GB 内存（用于进程与模型/向量缓存；若开启桌面、OCR 或本地模型建议更高配置），以及足够存放数据库、文档语料和专家工作区的磁盘空间。

### 方式一：PyPI / uv 安装（推荐，最可控）

```bash
# 使用 pip 安装到自有环境
pip install ydsz-worker

# 或使用 uv 安装为隔离的全局 CLI 工具
uv tool install ydsz-worker

# 按需附带本地向量模型与 OCR 支持
pip install "ydsz-worker[local-embedding,knowledge-ocr]"
```

`playwright` 已是核心依赖；若宿主机没有可用的 Chrome/Chromium 且未在仪表盘下载浏览器，可手动执行 `playwright install chromium` 下载浏览器内核。

### 方式二：安装脚本

文档 `scripts/README.md` 记录的远程一键安装地址如下（远程站点可用性以实际访问为准，本文未对公网地址做可达性担保）：

```bash
# macOS / Linux
curl -fsSL https://install.ydsz.ai/install.sh | bash
```

```powershell
# Windows PowerShell
irm https://install.ydsz.ai/install.ps1 | iex
```

也可以直接在克隆的仓库内运行本地脚本，支持 `--version <版本>`、`--from-source [目录]`、`--from-pypi`、`--extras browser`、`--mirror <PyPI镜像>`：

```bash
bash scripts/install.sh --help
bash scripts/install.sh --from-source
# Windows: scripts\install.ps1 或 scripts\install.bat
```

> **注意（脚本代码与注释不一致）**：当前 `scripts/install.sh`、`scripts/install.ps1`、`scripts/install.bat` 的实际默认 `YDSZ_HOME` 是 **`~/.ydsz`**（`%USERPROFILE%\.ydsz`），但脚本头部注释、帮助文本和 `scripts/README.md` 写的是 `~/.ydsz-worker`；同时服务端运行时 `Paths` 在未设置 `YDSZ_HOME` 时的默认数据根目录是 **`~/.ydsz-worker`**。生成的包装脚本按 `YDSZ_HOME`（默认 `~/.ydsz`）定位 `venv` 中的真实可执行文件。若使用脚本安装，建议在运行安装前和日常使用环境中统一显式设置 `YDSZ_HOME`（例如 `export YDSZ_HOME="$HOME/.ydsz-worker"` 写入 shell 配置），或直接改用方式一的 uv / PyPI 安装以避免路径混淆。

### 方式三：从源码运行（开发/二次开发）

本仓库通过 `[tool.uv.sources]` 引用仓库内的 `harness/`、`gateway/`、`memory/`、`browser/`，`uv sync` 会一并安装这些本地子包：

```bash
git clone https://gitee.com/njydsz/ydsz-worker.git
cd ydsz-worker

# 安装 Python 依赖（默认含 dev 依赖组）；按需追加本地向量/OCR extras
uv sync --extra local-embedding

# 构建前端到 src/ydsz/dashboard/（首次源码运行若 wheel 未带产物需先执行）
cd dashboard && npm ci && npm run build && cd ..

# 启动服务
uv run ydsz-worker run
```

### 初始化与首次启动

`ydsz-worker run` 支持两种初始化路径：

1. **Web 首次设置向导（默认推荐）**：直接执行 `ydsz-worker run`，打开 `http://127.0.0.1:8088` 按页面引导创建首个管理员、配置模型等。默认 `require_setup_password=true`，解锁口令见数据目录下的 `ydsz-login.txt`（也可由页面提示查看）。
2. **命令行预先初始化（适合自动化/无人值守）**：
   ```bash
   # --yes 表示非交互；此时必须显式提供 --admin-username（或 YDSZ_ADMIN_USERNAME）与合格密码
   ydsz-worker init --yes \
     --admin-username admin \
     --admin-password "<至少8位含字母和数字的强密码>"
   ```
   - `init` 会创建目录、播种内置插件、执行数据库迁移并创建管理员；若同名管理员已存在且密码合规，会幂等跳过创建。
   - 也可交互式运行 `ydsz-worker init` 按提示输入用户名和密码。
   - **`--force` 高危警告**：`init --force` 会先删除整个数据根目录（默认 `~/.ydsz-worker`）再重建，生产环境严禁随意使用。
   - 裸机直接运行 `ydsz-worker run` **不会**读取 `YDSZ_DEFAULT_PASSWORD` 自动建管理员；`YDSZ_DEFAULT_PASSWORD` 是 Docker entrypoint 首次启动引导专用变量。

### 启动参数、监听优先级与 HTTPS

`ydsz-worker run` 支持的参数：`--host`、`--port`、`--reload`、`--workers`、`--log-level`、`--ssl`、`--ssl-certfile`、`--ssl-keyfile`。

监听地址与端口解析优先级：

```
CLI 显式 --host/--port  >  环境变量 YDSZ_BIND_HOST / YDSZ_PORT  >  config.json  >  默认值 127.0.0.1:8088
```

显式传入 CLI `--host` / `--port` 时，会**立即持久化写回 `config.json`**。默认绑定 `127.0.0.1`；如需局域网或公网访问，使用 `--host 0.0.0.0` 并务必配置 HTTPS 或置于可信反向代理之后。

HTTPS 有两种方式：

- 自带证书直接启动：`ydsz-worker run --ssl --ssl-certfile /path/fullchain.pem --ssl-keyfile /path/privkey.pem`（或修改 `config.json` 的 TLS 配置）。
- 在管理后台配置 TLS / Let's Encrypt（ACME HTTP-01 挑战路径 `/.well-known/acme-challenge/{token}` 已内建支持），证书与 ACME 账户密钥存于数据目录 `ssl/` 下，详见 [docs/configuration.md](docs/configuration.md)。

### 系统服务托管（Linux / macOS / Windows）

```bash
ydsz-worker service start     # 未安装则先安装并启动（支持 --host/--port 先写入 config.json）
ydsz-worker service status    # 查看服务安装状态与 HTTP 健康检查
ydsz-worker service restart
ydsz-worker service stop
```

- **Linux（systemd）**：支持 `--scope user|system|auto`（`user` 单元在 `~/.config/systemd/user/`，`system` 单元在 `/etc/systemd/system/`；普通用户用 `sudo` 时默认仍安装该用户的 user 单元）。会写入 NOFILE 文件描述符及资源配置 drop-in。
- **macOS（launchd）**：支持 `--scope user|system|auto`。
- **Windows（Windows SCM，当前工作区新增）**：由 `src/ydsz/infra/setup/win_service.py` 实现，安装/查询/启停通过 `sc.exe` 调用，进程内通过 `ctypes` 调用 `advapi32` 实现 ServiceMain 与控制回调（不依赖 `pywin32`），服务名为 `ydsz`。`--scope system` 以 `LocalSystem` 运行；`--scope user` 以当前用户账户运行，需通过 `--password` 提供该账户密码（未提供时交互式询问）。安装系统服务需在**管理员权限**的 PowerShell / 终端中执行。
- `service stop` / `restart` / `status` 的 `--scope` 需与安装时的 scope 保持一致。

### 版本升级

```bash
ydsz-worker update --check      # 仅检查新版本
ydsz-worker update --yes        # 通过 PyPI 下载并安装新版本（--allow-prerelease 可含预发布版）
```

`update` 只替换程序包并保留数据目录（数据库、工作区、密钥和 `config.json`）；升级后需**重启进程或系统服务**使新版本生效，数据库迁移在下次启动时自动执行。以 `uv sync` / `pip install -e` 方式运行的可编辑源码安装会被拒绝自更新，请通过 `git pull` 更新源码后重新构建前端。跨版本升级前建议先运行 `ydsz-worker backup create`。

<a id="deployment"></a>

## Docker 与 Kubernetes 部署

容器资产统一收敛在 **`deploy/docker/`**（旧 `docker/` 目录已移除）；数据卷固定为 **`/data/.ydsz-worker`**，镜像统一为 **`ydsz-worker`**（`ydsz-worker:latest`），宿主机默认挂载 `${YDSZ_DATA:-~/.ydsz-worker}`。

| Compose 文件 | 用途 | 镜像 |
|--------------|------|------|
| `deploy/docker/docker-compose.yml` | 从本地源码构建并启动（含 `shm_size: 1gb`，完整镜像虚拟桌面需要） | 本地构建 `ydsz-worker:latest` |
| `deploy/docker/docker-compose.cn.yml` | 不本地构建，直接拉取国内镜像 | `ghcr.nju.edu.cn/tencentcloud/ydsz-worker:latest` |
| `deploy/docker/docker-compose.mobile.yml` | 远程真机（Android/Redroid）独立编排 | 本地构建 `ydsz-worker:latest` |
| `deploy/docker/docker-compose.postgres.yml` | 仅启动 PostgreSQL（供外部或联调使用） | `pgvector/pgvector:pg16` |
| `deploy/docker/docker-compose.cluster.yml` | 实验性：一库两副本 + 独立数据目录 | `ghcr.io/tencentcloud/ydsz-worker:latest` |

镜像区分 `full`（虚拟桌面、本地向量、OCR）与 `lite`（仅运行所需 + browser extra）两种变体，详见 [deploy/docker/README.md](deploy/docker/README.md)。

```bash
# 方式 A：本地源码构建启动
docker compose -f deploy/docker/docker-compose.yml up -d

# 方式 B：拉取镜像启动（不本地构建）
docker compose -f deploy/docker/docker-compose.cn.yml up -d

# 指定端口与首次管理员密码
YDSZ_PORT=9090 YDSZ_DEFAULT_PASSWORD='<强密码>' \
  docker compose -f deploy/docker/docker-compose.cn.yml up -d

# 手动 docker run（注意卷路径是 /data/.ydsz-worker）
bash deploy/docker/docker_build.sh
docker run -d --name ydsz-worker -p 8088:8088 \
  -e HOME=/data -e YDSZ_BIND_HOST=0.0.0.0 -e YDSZ_PORT=8088 \
  -e YDSZ_DEFAULT_PASSWORD='<强密码>' \
  -v ydsz-data:/data/.ydsz-worker \
  ydsz-worker:latest
```

关键路径与规则（以 `deploy/docker/docker-compose.yml` 和 `deploy/docker/docker-entrypoint.sh` 实测内容为准）：

- 容器内 `HOME=/data`，运行时数据目录为 **`/data/.ydsz-worker`**；Compose 默认挂载 `${YDSZ_DATA:-~/.ydsz-worker}` 到该目录（Compose 对字面 `~` 的展开依环境而异，生产建议显式设置 `YDSZ_DATA=/绝对路径`）。
- **首次管理员引导**：
  - 设置了合法的 `YDSZ_DEFAULT_PASSWORD`（至少 8 位、含字母和数字、非弱密码）且数据库尚未初始化时，entrypoint 调用 `ydsz-worker init` 创建管理员（用户名默认取 `YDSZ_ADMIN_USERNAME=admin`），凭据写入 `/data/.ydsz-worker/credential.txt`，请登录后立即修改密码。
  - 未设置或密码未通过策略时，不自动创建管理员，转为启动 Web 设置向导，向导解锁口令写入 `/data/.ydsz-worker/ydsz-login.txt`。
- **环境变量插值陷阱**：`deploy/docker/.env` 或根目录 `.env` 中的键只用于 Compose 文件变量插值；只有列在 `environment:` 下的变量才会传入容器（当前文件已传入 `YDSZ_*` 数据库项、`OPENAI_API_KEY`、`DASHSCOPE_API_KEY`、`LANGFUSE_*` 等）。自定义额外变量请加到 compose 的 `environment:` 或写入挂载数据目录中的 `env` 文件。变量完整模板见 [.env.example](.env.example)。

### Helm / Kubernetes（`deploy/helm/ydsz`）

Chart 名为 `ydsz`（`Chart.yaml` 版本 `0.1.0`，`appVersion` 为 `0.3.261223`）。当前默认行为：

- `replicaCount: 2`；Ingress 默认开启并启用 TLS（`ingress.tls.enabled=true`）与基于 Cookie 的会话亲和（Cookie 名 `YDSZ_AFFINITY`）。
- 默认同时部署 `pgvector/pgvector:pg16` PostgreSQL（`postgresql.enabled=true`）；也可设 `postgresql.enabled=false` 并填写 `database.host` 使用外部托管库（要求托管库允许 `CREATE EXTENSION vector`）。
- Chart **不渲染明文密码**，安装前需创建三个 Secret（示例见 `deploy/helm/ydsz/secrets.example.yaml`）：
  - `ydsz-admin`：字段 `username`、`password`，控制台管理员初始凭据（仅首次初始化使用）。
  - `ydsz-pg`：字段 `user`、`password`、`database`，PostgreSQL 连接信息。
  - `ydsz-tls`：Ingress TLS Secret（默认开启 TLS 时需要）。
- 定时任务和 IM 渠道通过数据库租约保证同一时刻只有一个副本执行；Chart 不含 HPA。

```bash
helm upgrade --install ydsz deploy/helm/ydsz \
  -n ydsz --create-namespace \
  --set image.repository=<可访问的镜像仓库> \
  --set image.tag=<已发布且包含完整运行时的版本标签>
```

**Helm 部署注意事项**：

- `values.yaml` 默认 `image.repository` 为 `ghcr.io/tencentcloud/ydsz`，且 `image.tag` 为空时回退到 Chart `appVersion`（已随本版升至 `0.5.261223`）。该仓库属于上游引用，使用前请确认镜像确实已发布，或覆盖为自有构建推送的镜像，并**显式指定 `image.tag`**（本地向量、OCR、桌面需 `full` 标签）。
- 多副本时 `YDSZ_HOME` 位于 `emptyDir`（非共享持久卷），因此专家文件工作区必须使用 PostgreSQL、OpenSandbox、CubeSandbox 或对象存储等可跨副本访问的后端，不能依赖单机本地磁盘。
- 更多说明见 [deploy/helm/ydsz/README_CN.md](deploy/helm/ydsz/README_CN.md)（其中引用的 `docs/cluster_CN.md` 在当前仓库不存在，请以模板和 `values.yaml` 实际定义为准）。

<a id="desktop-client"></a>

## 桌面客户端

`desktop/` 是独立于 Web 远程桌面的**本地桌面客户端壳**：基于 Wails v3 + Go 编写，内嵌绿色便携版 Python 运行时（green portable Python），在本地拉起完整服务并提供原生窗口。它与 Docker/服务器部署的区别在于：

- 默认复用 `~/.ydsz-worker`（或 `YDSZ_HOME`）作为数据目录；便携运行时首次启动解压到 `~/.ydsz-worker/portable/`，壳自身设置存于 `desktop-settings.json`。
- 也可通过 `YDSZ_DESKTOP_URL=http://127.0.0.1:8088` 直接连接已运行的远端 Ydsz Worker 而跳过本地便携运行时。
- 运行时升级由客户端侧 `ydsz-worker` 机制负责；升级解压新运行时前会在 `~/.ydsz-worker/backups/` 自动创建 SQLite 一致性备份，随后执行正常数据库迁移，且不会降级到更旧版本。外部 PostgreSQL 由部署者自行管理，不被桌面壳复制。

### 本地构建与开发调试

完整打包需在目标平台本机执行（Wails 不做跨平台交叉打包；Windows 的 NSIS 安装包还需 `makensis`）：

```bash
# 端到端构建前端、便携运行时与桌面安装包
bash desktop/package-release.sh
# 或复用已生成的便携包
bash desktop/package-release.sh darwin-arm64 --reuse-portable
```

只编译 Wails 壳或连接已运行服务调试（需 Go 1.25+ 与 `wails3 v3.0.0-beta.13`）：

```bash
go install github.com/wailsapp/wails/v3/cmd/wails3@v3.0.0-beta.13
cd desktop/src
go mod tidy
wails3 build
YDSZ_DESKTOP_URL=http://127.0.0.1:8088 wails3 dev
```

### 产物命名规范

产物命名来自 `desktop/README.md` 与 `scripts/release_download_links.py`，格式为 `ydsz-worker-<kind>-<os>-<arch>-<version>.<ext>`：

| 类型 | 平台与文件名示例 |
|------|------------------|
| Windows NSIS 安装包 | `ydsz-worker-desktop-windows-amd64-<version>.exe` / `windows-arm64` |
| macOS DMG | `ydsz-worker-desktop-darwin-arm64-<version>.dmg` / `darwin-amd64`（拖入 `Ydsz.app`） |
| Linux 压缩包 | `ydsz-worker-desktop-linux-amd64-<version>.tar.gz`（仅含 GUI 二进制） |
| 绿色便携运行时 | `ydsz-worker-portable-<os>-<arch>-<version>.zip` |

桌面构建发布由 `.github/workflows/ydsz-desktop.yml` 驱动；请勿使用旧文档中的 `YdszDesktop-*` 命名。

<a id="web-and-api"></a>

## Web 控制台与 API

启动后默认访问 `http://127.0.0.1:8088`。主要前端路由（来自 `dashboard/src/routes/index.tsx`）：

| 路由 | 功能 |
|------|------|
| `/chat` | 专家与专家团队对话、附件、审批、Git/检查点面板、ACP 会话模式选择 |
| `/experts` | 专家创建、模板与 MBTI 选择、共享与发布、模型与技能配置 |
| `/tasks` | 定时任务（Cron）管理 |
| `/connectors` | 连接器授权与 MCP 配置 |
| `/skill-packages` | 技能包管理、导入导出、共享范围与下载策略 |
| `/knowledge-bases` | 知识库、文档分块、命中测试、图谱与共享管理 |
| `/market` | 统一市场（技能、专家、插件、连接器） |
| `/personalization/*` | 个性化、技能、主题等相关配置 |
| `/bridge` | 跨实例 Bridge 连接管理 |
| `/acp` | 出站 ACP Runner、Host 与受管代理配置 |
| `/workbench` | 浏览器内终端与远程浏览器工作台 |
| `/remote-desktop` | 远程桌面查看与键鼠控制 |
| `/token-usage` | 用量与延迟分析 |
| `/apps/:pluginId/:appId` | 插件前端应用页面 |
| `/admin/*` | 管理员专属页面：用户/用户组与资源授权、模型、存储后端、安全与 SSO、TLS、可观测、备份与系统设置等 |

**HTTP / WebSocket API**：

- 所有业务 API 挂载在 `/api` 前缀下。在当前代码上调用 `build_app` 生成的 OpenAPI 实测包含 **549 个 paths、685 个 HTTP 操作、42 个 tags**（数值随工作区改动变化，仅供量级参考）。
- 核心 WebSocket 路由（挂载后实测）：
  - `/api/agents/{agent_id}/chat/ws`（聊天）
  - `/api/notifications/ws`（通知）
  - `/api/agents/{agent_id}/terminal/ws`（终端）
  - `/api/browser-stream/ws`（浏览器画面流）
  - `/api/desktop-stream/ws`（远程桌面画面流）
  - `/api/bridge/ws`（Bridge 连接）
  - `/api/voice/stt-stream`（语音识别流）
  - 开启 `capabilities.mobile.enabled=true` 后另有 `/api/mobile-stream/ws`、`/api/mobile/adb/shell/ws`。
- **API 文档开关**：`enable_api_docs` 默认 `false`。关闭时 `api/app.py` 会同时把 `openapi_url` 设为 `None` 且不挂载 `/api/docs` —— 即 **`/api/docs` 和 `/api/openapi.json` 都不可访问**（`docs/configuration.md` 中“关闭文档仍保留 openapi.json”的说法与代码不符）。在 `config.json` 设置 `"enable_api_docs": true` 并重启后，可同时访问 `http://127.0.0.1:8088/api/docs` 和 `http://127.0.0.1:8088/api/openapi.json`。

<a id="cli-reference"></a>

## CLI 速查

安装后命令入口为 `ydsz-worker`（源码目录下可用 `uv run ydsz-worker`）。`--version` 实测输出 `ydsz-worker v0.5.261223`。当前 `src/ydsz/cli/registry.py` 共注册 **24 个一级命令**（以下子命令均经 `--help` 实测）：

| 一级命令 | 主要子命令 | 说明 |
|----------|-----------|------|
| `acp` | （无子命令，`--agent` 等参数） | 以 stdio ACP 服务端启动，供 IDE 接入 |
| `admin` | `audit`、`overview`、`providers`、`rotate-jwt-secret` | 本地数据库管理操作与 JWT 密钥轮换 |
| `agent` | `create`、`delete`、`experts`、`from-expert`、`list`、`reload`、`start`、`stop`、`use` | 专家生命周期与默认专家切换 |
| `backup` | `auto`、`create`、`restore` | 备份与恢复（含自动备份状态与单次运行） |
| `bridge` | `agents`、`connect`、`create`、`delete`、`disconnect`、`get`、`list`、`patch`、`probe` | 跨实例 Bridge 管理 |
| `captcha` | `reset` | 本地数据库登录验证码维护 |
| `channel` | `bind`、`config`、`create`、`delete`、`feishu-setup`、`get`、`list`、`patch`、`test` | IM 渠道配置与测试（**没有 `channel install`**） |
| `chats` | `create`、`delete`、`gc-orphans`、`get`、`list`、`repl`、`send`、`update` | 会话管理与命令行 REPL 对话 |
| `clean` | （无子命令，`--all` 等参数） | 清理 CLI 状态文件或清空数据目录（高危） |
| `cls` | `config`、`create-api-key`、`show`、`test` | 腾讯云 CLS 追踪配置与测试 |
| `completion` | `install`、`show` | Shell 自动补全安装与输出 |
| `config` | `set-user`、`show` | 查看/设置 CLI 默认参数（`~/.ydsz-worker/cli_state.json`） |
| `cron` | `create`、`delete`、`list`、`run-now` | 定时任务管理 |
| `init` | （无子命令，见上文章节） | 初始化数据目录、迁移与首个管理员 |
| `memory` | `list`、`slim` | 通过运行中的本地服务执行记忆维护 |
| `models` | `active`、`config`、`list`、`ollama-list`、`ollama-pull`、`ollama-rm`、`presets` | 模型目录、Ollama 模型与默认模型设置 |
| `plugin` | `install`、`list`、`reload`、`uninstall` | 第三方插件安装与管理 |
| `provider` | `create`、`delete`、`list`、`test` | 模型供应商配置与连通性测试 |
| `run` | （无子命令，见启动参数） | 前台启动服务（API + Dashboard + Gateway + Cron） |
| `service` | `restart`、`start`、`status`、`stop` | systemd / launchd / Windows SCM 系统服务管理 |
| `skills` | `config`、`disable`、`enable`、`list` | 专家级技能开关与配置 |
| `update` | （无子命令，`--check`、`--yes` 等） | 通过 PyPI 检查并安装新版本 |
| `user` | `create`、`delete`、`disable`、`list`、`passwd`、`role`、`set-email` | 用户账号与角色管理 |
| `version` | （无子命令） | 显示已安装版本 |

常用示例（不确定的参数组合请先运行 `<命令> --help`）：

```bash
ydsz-worker models presets                  # 查看内置模型供应商预设
ydsz-worker models config                   # 交互式按预设创建供应商并设置默认模型
ydsz-worker provider list                   # 列出已配置供应商
ydsz-worker channel list                    # 列出专家渠道
ydsz-worker channel config                  # 交互式创建/修改渠道
ydsz-worker channel bind                    # 扫码绑定（QQ / 企微 / 微信等）
ydsz-worker skills list --agent main        # 查看指定专家技能
ydsz-worker cron list                       # 查看定时任务
ydsz-worker user list                       # 查看用户列表
ydsz-worker chats repl                      # 进入命令行交互对话
```

完整命令说明见 [docs/cli.md](docs/cli.md)（个别新增子命令以实际 `--help` 为准）。

<a id="configuration"></a>

## 配置与数据目录

### 配置来源与加载顺序

- 主配置文件为 `{YDSZ_HOME}/config.json`（`YDSZ_HOME` 默认 `~/.ydsz-worker`），环境变量可覆盖对应配置项；数据目录下的 `env` 文件也会被读取（见 `env_file_path` / `apply_env_file`）。
- `config.json` 中的常见字段（字段名均来自 `src/ydsz/config.py`）：

| 配置键 / 结构 | 默认值 | 说明 |
|---------------|--------|------|
| `database` | SQLite | 控制面数据库配置（SQLite 路径或 PostgreSQL DSN/host/port/db/user/password 等） |
| `timezone` | `Asia/Shanghai` | 进程与定时任务默认时区 |
| `max_upload_mb` | `100` | 上传文件大小上限（MiB），允许范围 `1`–`1024` |
| `enable_dashboard` | `true` | 是否挂载 Web 前端页面 |
| `enable_api_docs` | `false` | 同时控制 `/api/docs` 与 `/api/openapi.json` |
| `require_setup_password` | `true` | 首次设置向导是否要求输入解锁口令 |
| `knowledge.index_concurrency` / `knowledge.index_timeout_seconds` | `2` / `300` | 知识库索引并发数与单文档索引超时秒数（仅背压参数；启用开关在系统设置中） |
| `capabilities.mobile.enabled` | `false` | 是否挂载移动端 API 路由 |
| `tls` | 关闭/按需 | HTTPS 证书与 ACME 配置 |

### 常用环境变量

| 环境变量 | 作用 |
|----------|------|
| `YDSZ_HOME` | 运行时数据根目录（默认 `~/.ydsz-worker`） |
| `YDSZ_BIND_HOST` / `YDSZ_PORT` | 监听地址与端口（优先级低于显式 `--host/--port`，高于 `config.json`） |
| `YDSZ_LOG_LEVEL` | 日志级别（默认 `info`） |
| `YDSZ_ADMIN_USERNAME` / `YDSZ_ADMIN_PASSWORD` / `YDSZ_ADMIN_DISPLAY_NAME` | `ydsz-worker init` 的管理员用户名、密码与显示名参数来源 |
| `YDSZ_DEFAULT_PASSWORD` | **仅 Docker entrypoint 首次引导**使用的初始管理员密码 |
| `YDSZ_DATABASE_DRIVER` / `YDSZ_DATABASE_URL` / `YDSZ_DATABASE_SQLITE_PATH` | 控制面数据库驱动、连接串与 SQLite 路径 |
| `YDSZ_DATABASE_HOST` / `YDSZ_DATABASE_PORT` / `YDSZ_DATABASE_NAME` / `YDSZ_DATABASE_USER` / `YDSZ_DATABASE_PASSWORD` | PostgreSQL 分项连接参数 |
| `OPENAI_API_KEY` / `DASHSCOPE_API_KEY` 等 | 对应模型供应商凭据（也可在仪表盘配置） |
| `YDSZ_SSRF_ALLOWLIST` / `YDSZ_SSRF_ALLOW_HTTP` | SSRF 防护白名单与 HTTP 放行控制 |
| `YDSZ_CAPTCHA_PROVIDER` / `YDSZ_CAPTCHA_SITE_KEY` / `YDSZ_CAPTCHA_SECRET` / `YDSZ_CAPTCHA_V3_MIN_SCORE` | 登录验证码引导快照配置（修改后需重启） |
| `LANGFUSE_PUBLIC_KEY` / `LANGFUSE_SECRET_KEY` / `LANGFUSE_BASE_URL` / `LANGFUSE_TRACING_ENABLED` | Langfuse SDK 凭据与 SDK 级追踪开关（无 `YDSZ_LANGFUSE_ENABLED` 变量） |

**界面语言**：语言**不是 `config.json` 的键**。解析顺序为：用户已保存的语言偏好 → 请求头 `Accept-Language` → 渠道上下文提示；支持 `zh`（中文）与 `en`（英文），无匹配时默认回退 `en`。

### 控制面数据库与专家文件存储的区别

- **控制面数据库**保存用户、权限、专家元数据、会话索引、渠道与 Cron 配置、市场与授权关系，默认是 `~/.ydsz-worker/ydsz.db`（SQLite WAL），也可配 PostgreSQL，启动自动执行迁移（当前最高迁移 `032`）。
- **专家文件工作区**（代码、文档、记忆库、技能副本）通过 `HarnessAgent.workspace`（`BackendWorkspace`）读写，业务代码不应绕过该接口直接操作底层内容文件。本地磁盘模式下默认位于 `~/.ydsz-worker/agents/<agent_id>/`；也可切换为前文列出的 12 种存储后端之一。
- **WebDAV 仅属于远程备份目标**，不在专家工作区 `row_to_backend_spec` 可解析的后端类型列表中。

### 数据目录结构

```
~/.ydsz-worker/                         # YDSZ_HOME 根目录（也可用环境变量改到其他路径）
├── config.json                         # 进程主配置
├── env                                 # 可选环境变量文件（按行 KEY=VALUE）
├── ydsz.db                             # 默认 SQLite 控制面数据库（WAL）
├── cli_state.json                      # CLI 默认参数状态
├── secrets/                            # JWT 密钥等敏感材料
├── security/tool_guard/                # 用户可编辑的 Shell 命令护栏规则
├── ssl/                                # TLS 证书与 ACME 账户密钥
├── logs/                               # 运行日志
├── backups/                            # 本地备份归档
├── knowledge/                          # 知识库文件
├── skill-packages/                     # 全局技能包内容
├── avatars/                            # 用户与角色头像
├── agents/<agent_id>/                  # 默认本地模式下的专家工作区
│   ├── .ydsz/                          # 新专家：memory.sqlite、.env、auth/ 等
│   └── inbound/                        # 对话上传附件
├── ydsz-login.txt                      # 首次设置向导解锁口令（仅向导模式）
└── credential.txt                      # Docker 首次引导生成的凭据文件（仅 Docker）
```

<a id="architecture"></a>

## 架构与项目结构

### 进程架构

`src/ydsz/launch.py` 是唯一同时导入 `infra/server.py` 与 `api/app.py` 的组合根：启动 `YdszServer`，调用 `build_app(server)` 构建 FastAPI 应用，再由 uvicorn 提供服务（支持 TLS 双监听、ACME HTTP 伴随服务、`workers` 与 `reload`）。详细设计见 [docs/architecture.md](docs/architecture.md)。

![Ydsz Worker 系统总体架构](docs/assets/architecture-overview.png)

### 统一消息链路

Web 控制台、IM 渠道、Cron 定时任务与 ACP 委派共用同一套会话路由与 Agent 执行内核，不依赖外部消息队列：

![Ydsz Worker 统一消息链路与运行时数据流](docs/assets/message-flow.png)

<details>
<summary>展开查看纯文本进程与消息链路简图</summary>

```text
ydsz-worker run
  └── launch.py（组合根）
        ├── YdszServer.start()                         # 领域服务装配与生命周期
        │     ├── DatabasePool                         # SQLite(WAL) 或 PostgreSQL
        │     ├── SharedServices / RepoBundle          # 仓储与共享配置依赖注入
        │     ├── 全局 AgentManager                    # 管理所有 AgentRuntime / HarnessAgent
        │     │     └── HarnessAgent（ydsz-harness）    # 基于 LangGraph 的单专家运行时 + 工作区
        │     ├── 进程级 IM Gateway（ydsz-gateway）     # 12 种内置 IM 渠道连接
        │     ├── 进程级 CronManager（APScheduler）     # 定时任务与触发器
        │     └── UserManager / 插件 / 记忆 / 备份等
        └── FastAPI app（uvicorn）
              ├── /api/*   REST、SSE、WebSocket（JWT / Setup Lockdown / Bridge 中间件）
              └── /*       React SPA 静态资源与前端路由回退

统一消息链路（Web / IM / Cron 共用）：
  InboundMessage（Web 表单或 IM 网关或 Cron 触发）
    -> Gateway GlobalProcessor（会话路由、渠道能力适配）
    -> ThreadRegistry（thread 与专家运行实例绑定）
    -> HarnessAgent / LangGraph（模型推理、工具调用、MCP、HITL 审批）
    -> 历史版本投影（infra/history/projection.py）与 SSE/WS/IM 回复流
```

</details>

**架构要点**：

- 渠道连接与 Cron 调度是**进程级单例**，不是每个专家各自启动一套 `ChannelManager`/`CronManager`（旧 README 架构图的这一点不准确）。
- 整个平台不依赖外部消息队列；进程重启后根据控制面数据库重新加载配置、恢复调度并重建运行状态。
- 多副本（如 Helm）部署时依赖数据库租约保证 Cron 与 IM 单副本活跃，并通过 Ingress Cookie 亲和路由 Web 请求。

### 模块分层与依赖硬约束

| 模块 | 职责 | 禁止事项（摘要） |
|------|------|------------------|
| `src/ydsz/config.py` | 纯环境/文件配置模型 | 不得导入 `infra/`、`api/`、`cli/`、`launch.py` |
| `src/ydsz/infra/` | 领域核心（agents、db、gateway、cron、knowledge、skills、connectors、backup 等） | 不得反向导入 `api/`、`cli/`、`launch.py` |
| `src/ydsz/infra/db/repos/` | 一表一仓储，纯 SQL | 不得导入 `agents/`、`gateway/`、`api/` 等上层编排模块 |
| `src/ydsz/infra/utils/` | 纯工具函数（路径、ULID、env 等） | 不得导入其他非 utils 的 `infra/*` 包 |
| `src/ydsz/api/` | HTTP 适配、鉴权、SSE/WS、OpenAPI | 路由保持薄层，不写领域规则；不得导入 `cli/`、`launch.py` |
| `src/ydsz/cli/` | Click 命令行（离线 DB / 内嵌 Server / 桥接 / 外部 OS 四种执行层） | 不得导入 `api/` |
| `src/ydsz/dashboard/` | 前端构建产物（wheel 内打包） | **禁止直接编辑**；源码在根目录 `dashboard/` |

完整边界规范见 [AGENTS.md](AGENTS.md)。

### 仓库目录布局

```
ydsz-worker/
├── pyproject.toml / uv.lock / Makefile / mise.toml / AGENTS.md
├── src/ydsz/                 # Python 主包
│   ├── config.py             # YdszConfig 与环境变量覆盖
│   ├── launch.py             # 组合根：YdszServer + build_app + uvicorn
│   ├── version.py            # 版本号
│   ├── infra/                # 领域核心
│   ├── api/                  # FastAPI 路由、鉴权、中间件与 OpenAPI
│   ├── cli/                  # Click CLI 命令
│   ├── i18n/                 # 后端语言包（zh / en）与 tr()
│   └── dashboard/            # 前端构建产物（由构建脚本生成）
├── dashboard/                # React + TypeScript 前端源码（Vite）—— 改前端在这里改
├── harness/                  # ydsz-harness 子包源码
├── gateway/                  # ydsz-gateway 子包源码
├── memory/                   # ydsz-memory 子包源码
├── browser/                  # ydsz-browser 子包源码
├── desktop/                  # Wails 桌面客户端（portable/、src/、package-release.sh）
├── plugins/                  # 9 个示例插件目录
├── website/                  # 产品官网（React + Tailwind）
├── docker/                   # 本项目标准 Docker 构建、Compose 与入口脚本
├── deploy/                   # 上游 Docker 布局与 Helm Chart（deploy/helm/ydsz）
├── scripts/                  # 安装脚本（install.sh/ps1/bat）、构建与发布辅助脚本
├── docs/                     # 设计、部署、CLI、架构等专题文档
└── tests/                    # pytest 测试（unit/、integration/，另含 live 测试配置）
```

<a id="development"></a>

## 二次开发与测试

### 开发环境

推荐使用 `mise.toml` 中的工具版本（Python 3.12、Node 20、npm 10、uv）。后端 CI 当前在 `ubuntu-latest` 上运行 Python `3.12` 和 `3.13`（`.github/workflows/ci-backend.yml`；`AGENTS.md` 中提到 Windows CI 的描述与当前 workflow 文件不完全一致）。

```bash
# 1. 安装 Python 依赖（uv sync 默认包含 dependency-groups.dev）
uv sync

# 2. 安装并构建前端（输出到 src/ydsz/dashboard/）
cd dashboard && npm ci && npm run build && cd ..

# 3. 启动后端（默认 127.0.0.1:8088）
uv run ydsz-worker run

# 另开终端启动前端开发服务器（Vite，默认端口 5173，代理后端 8088）
make dev-frontend
# 可用环境变量：VITE_DEV_PORT 修改 Vite 端口，VITE_API_PORT 修改代理的后端端口
```

前端生产构建脚本 `npm run build` 会依次执行 `tsc -b && vite build`；`make build-frontend` 会执行 `npm ci` 后运行 `npm run build`，输出目录固定为 `src/ydsz/dashboard/`。

### Makefile 目标与质量门禁

| 命令 | 实际行为 | 是否改写源码文件 |
|------|----------|------------------|
| `make test` | 自动检测 uv 后执行 `uv run pytest -n auto -m "not live"` | 否（仅测试缓存） |
| `make test-fast` | 在排除 `live` 基础上再排除 `slow` 标记 | 否 |
| `make lint` / `make typecheck` | Ruff 检查 / mypy 类型检查 | 否（以 Makefile 对应目标为准） |
| `make format` / `make format-all` | Ruff `--fix` / `format` 与前端 Prettier `--write` | **是，会修改文件** |
| `make all` | `format-all + lint + typecheck + test`（仓库默认交付门槛） | **是，先格式化写入** |
| `make check-all` | `lint-all typecheck-all test` | 否（不含格式化写入） |
| `make build` | `build-frontend` + `build-wheel` | 写入构建产物目录 |

> **脏工作区提示**：在存在大量未提交改动的工作区中，不建议直接执行 `make all` 或 `make format-all`，因为格式化步骤可能把无关文件大面积重排，污染 diff。只想验证测试与非写入检查时，优先使用 `uv run pytest ...`、`make lint`、`make typecheck` 和 `make check-all`。
>
> **Git Hooks 说明**：`AGENTS.md` 和 Makefile 的部分注释提及 `.githooks/pre-commit` 与 `make install-hooks`，但**当前检出的仓库中不存在 `.githooks/` 目录**，Makefile 中 `install-hooks` 的提示文案（`make precommit`）也与目标名不一致。本文不将其列为开箱即用的检查项，请勿在未确认前盲目运行 `make install-hooks` 改写 Git 配置。

### 测试规范

- 始终通过 `uv run pytest` 运行测试（不要直接调用裸 `pytest`）。
- 默认排除标记为 `live` 的测试；`tests/live/` 需要真实模型或对象存储凭据（如 `OPENAI_API_KEY` 等），缺少对应环境变量时会自动跳过，切勿把真实密钥提交进仓库。
- 运行迁移或涉及数据库的测试时注意区分 SQLite 与 PostgreSQL 参数化路径；部分 PG 测试需要专用测试库环境（如 `YDSZ_TEST_DATABASE_URL`）。

<a id="security-privacy"></a>

## 安全与隐私建议

- **公网暴露前必做**：默认服务只监听 `127.0.0.1`；若改为 `0.0.0.0` 或反向代理暴露公网，请开启 HTTPS（或 `run --ssl`）、设置强管理员密码并启用 MFA，按需启用非默认的强验证码提供商（Turnstile / hCaptcha / 腾讯云等）。
- **密钥轮换**：管理员可使用 `ydsz-worker admin rotate-jwt-secret` 轮换 JWT 密钥；泄露后请及时撤销 OAuth/MCP 授权与各模型供应商 Key。
- **最小权限运行**：专家的工具调用建议保留 HITL 审批，Shell 护栏规则放在 `security/tool_guard/` 下按环境收敛；为生产专家配置非管理员、沙箱（Docker / OpenSandbox / CubeSandbox / E2B）或受限工作区后端。
- **SSRF 与附件安全**：连接器、网页抓取、自定义 MCP 等出站请求受 SSRF 规则约束，非必要不要开启 `YDSZ_SSRF_ALLOW_HTTP` 或添加过宽白名单。
- **密钥脱敏**：渠道、存储、连接器与模型配置在 API 响应中经 `secret_fields.py` 等逻辑脱敏；但部署者仍应保护 `~/.ydsz-worker/secrets/` 与 `.env` 文件的文件系统权限。
- **安全漏洞报告**：请按 [SECURITY.md](SECURITY.md) 的渠道私密报告，不要在公开 Issue 中附带真实凭据或漏洞利用细节。

<a id="roadmap"></a>

## 当前状态与路线图

### 已交付（代码已验证）

- 多用户 JWT、用户组 8 类资源授权、OIDC/OAuth/LDAP SSO、MFA（TOTP/Passkey/恢复码）、设备凭证、登录验证码。
- 43 个模型供应商预设、34 个带清单的内置专家模板、16 种 MBTI、子代理库、12 种内置 IM 渠道、Cron 与 HITL 审批卡片。
- RAG 知识库（向量 + 关键词 + Rerank + 引用）、OCR 可选扩展，以及**已挂载 HTTP 端点和 PostgreSQL 支持的知识图谱**。
- 53 种内置连接器（OAuth/MCP）与自定义 MCP、技能包共享/授权与 `copy_policy`、39 个内置种子插件、主题包与插件前端应用、**支持四类资源的统一市场（`/market`）**。
- Bridge 跨实例协同、ACP 双向（10 个内置出站 Runner + 入站 stdio 服务 + 会话模式）、工作台终端与浏览器、远程桌面流与 Computer Use、Tailscale 插件。
- 12 种专家工作区后端、本地备份与 **WebDAV / COS / S3** 远程备份、工作区 Git 与每轮文件检查点/回合续跑、只读会话分享、用量分析与 Langfuse / 腾讯云 CLS。
- Wails 桌面客户端源码与打包流水线，以及 `docker/`、`deploy/docker` 和 `deploy/helm/ydsz` 部署配置。

### Beta / 有条件可用

- **AgentTeams（专家团队）**：当前标记为 Beta，受成员构成与不可嵌套等约束。
- **集群 Compose（`deploy/deploy/docker/docker-compose.cluster.yml`）**：标记为实验性配置；生产多副本建议优先参考 Helm 方案并自行验证存储后端。

### 规划中（尚未作为已交付能力提供）

以下项目来自产品需求文档与路线规划，**当前代码尚未完整交付，不应写成现有亮点**：

- **自进化 / 技能自动蒸馏**：自动把日常对话蒸馏为可复用技能的闭环仍在规划阶段（旧 README 曾把“自进化”写成已实现亮点，属于超前表述）。
- **企业知识大脑**：更深层的跨库企业知识治理与推理。
- **对话式控制面深化**：让聊天覆盖更多管理后台操作。
- **云边协同**：本地运行与云端弹性算力卸载结合。
- **原生移动端 App**：当前只有响应式 Web/PWA 和受开关保护的部分移动端 API，原生 App 未在本仓库交付。

路线图可能随项目演进调整，具体以代码实现和 [CHANGELOG.md](CHANGELOG.md) 为准。

### 与 Octop 生态的关系

Ydsz Worker 构建在 [Octop](https://github.com/TencentCloud/Octop) 开源生态基础之上，仓库内的 `harness/`、`gateway/`、`memory/`、`browser/` 对应 Octop 生态中的 agent harness、IM gateway、memory 与 browser 子系统（包名改为 `ydsz-*`），并在此基础上叠加了企业权限、知识图谱、连接器目录、市场、ACP 增强、中文本地化等企业向功能。项目会参考上游演进进行选择性移植，但不作未经验证的逐版本同步时间承诺。

<a id="docs-and-license"></a>

## 文档导航与许可证

| 文档 | 内容 | 阅读提示 |
|------|------|----------|
| [AGENTS.md](AGENTS.md) | 模块边界、开发命令与 AI 编码代理约定 | 部分 CI/钩子描述滞后，以实际文件为准 |
| [CONTRIBUTING.md](CONTRIBUTING.md) | 贡献流程与分支规范 | — |
| [CHANGELOG.md](CHANGELOG.md) | 版本变更记录 | — |
| [docs/architecture.md](docs/architecture.md) | 架构设计与模块分层 | — |
| [docs/user-guide.md](docs/user-guide.md) | 用户手册 | — |
| [docs/configuration.md](docs/configuration.md) | `config.json` 与环境变量详解 | 关于关闭 docs 后 `openapi.json` 的描述滞后 |
| [docs/cli.md](docs/cli.md) | CLI 详细参考 | 新子命令以 `--help` 为准 |
| [docs/api.md](docs/api.md) | HTTP API 说明 | 部分新知识图谱/ACP 端点未完全同步，以 OpenAPI 为准 |
| [docs/connectors.md](docs/connectors.md) | 连接器目录、鉴权与 MCP 模式 | — |
| [docs/acp.md](docs/acp.md) | ACP 接入指南 | 文档列 7 个内置 Runner，代码实际 10 个 |
| [docs/expert-teams.md](docs/expert-teams.md) | AgentTeams 专家团队说明 | Beta 功能 |
| [docs/bridge.md](docs/bridge.md) | Bridge 跨实例协同 | — |
| [docs/ldap.md](docs/ldap.md) | LDAP 认证配置 | — |
| [docs/memory-slim.md](docs/memory-slim.md) | 记忆瘦身运维说明 | — |
| [docs/versioned-history.md](docs/versioned-history.md) | 版本化消息历史与投影 | — |
| [docs/agent-backend-file-io.md](docs/agent-backend-file-io.md) | 专家工作区文件读写规范 | — |
| [docs/Ydsz Worker 产品需求文档.md](<docs/Ydsz Worker 产品需求文档.md>) | 产品需求与规划（PRD） | 含规划项与少量滞后状态，以代码为准 |
| [scripts/README.md](scripts/README.md) | 安装脚本远程地址与参数 | 脚本实际默认 `YDSZ_HOME` 与文档说明不一致，见快速开始 |
| [desktop/README.md](desktop/README.md) | 桌面客户端打包与产物说明 | — |
| [deploy/helm/ydsz/README_CN.md](deploy/helm/ydsz/README_CN.md) | Helm 多副本部署说明 | 引用上游镜像与缺失的 `docs/cluster_CN.md` |

根目录统一只维护本文件（`README.md`）作为项目说明入口，最新准确信息请以本文件和源码为准。

本项目基于 [MIT License](LICENSE) 开源。主要依赖生态：[LangGraph](https://github.com/langchain-ai/langgraph)、[LangChain](https://github.com/langchain-ai/langchain)、[FastAPI](https://github.com/fastapi/fastapi)。
