# 云顶数字工作台（Ydsz Worker）产品需求文档（PRD）

| 项目 | 内容 |
| --- | --- |
| 产品名称 | Ydsz Worker（云顶数字工作台） |
| 版本 | v0.5.261223（`X.Y.YYMMDD`：发布批次 5，构建日期 2026-12-23） |
| 上一版本 | v0.4.261223（2026-12-23，电脑操控 / Tailscale / 远程备份 / 部署包） |
| 文档状态 | 与平台 v0.5.261223 代码同步 |
| 更新日期 | 2026-12-23 |
| 许可 | MIT |
| 适用读者 | 产品、研发、测试、运维及贡献者 |

> 本 PRD 描述当前代码库实际交付的产品能力，作为需求基线；功能细节以 `README.md`、`docs/` 下各专题文档和 `CHANGELOG.md` 为准。版本号采用 `X.Y.YYMMDD`（发布批次 + 构建日期），与镜像 tag、Git tag 保持一致。
>
> 本 PRD 基线建立于 v0.2.261222（首次覆盖自 v0.1.261020 起已交付的全部能力）；v0.3.261223 增补账号安全（MFA / Passkey / 设备凭证）、用户组资源授权、会话共享、工作区版本控制与回合检查点、主题包与插件 App、Token 用量分析、记忆共享、ACP Host 与受管代理、腾讯云 CLS 可观测、连接器扩容等能力；v0.4.261223 增补电脑操控、Tailscale 组网、远程备份、桌面端流 API、`deploy/` 部署包与 office-documents 技能，并调整移动端形态；v0.5.261223 增补聊天会话模式、Windows 服务、电脑操控守卫、密钥字段工具与 PG 知识图谱、记忆可视化回顾。编号需求（DEP/AUTH/AGT/…）为验收与追踪单元。

---

## 修订记录

| 版本 | 变更说明 |
|------|----------|
| v0.2.261222 | 首版 PRD。基于代码逐域梳理：产品概述、架构、18 个功能域编号需求、非功能需求、数据模型、验收基线。 |
| v0.3.261223 | 同步 dev 分支 12-23 全部交付：新增 MFA/WebAuthn、设备凭证、用户组授权、会话共享、工作区 Git 与检查点、主题包/插件 App、用量分析、记忆共享、ACP Host/受管代理、CLS、5 个连接器；关闭 RSV-01/RSV-03；更新 schema、错误码、连接器、CLI、测试基线等数字。 |
| v0.4.261223 | 同步同日后续提交：新增电脑操控（Computer Use）与 `infra/control/`、Tailscale 完整运行时、远程备份、桌面端路由、`deploy/`（Docker Compose + Helm ydsz）、office-documents 技能与 open-computer-use 连接器；关闭 RSV「Tailscale / 电脑操控」；移动端宿主探针移除。 |
| v0.5.261223 | 同步同日第三批交付：新增聊天会话模式（Session Mode 菜单与 ACP 会话模式路由）、Windows 服务（`service` CLI、`infra/setup/win_service.py`、服务停机 Hook）、电脑操控守卫（活动检测 / 开关 / 共享资产防护）、`infra/utils/secret_fields` 密钥字段工具、PostgreSQL 知识图谱与沙箱后端加固、记忆可视化回顾；补充产品商业介绍材料。 |

---

## 1. 产品概述

### 1.1 产品定位

Ydsz Worker 是开源、自托管的企业级 AI 助手平台：单进程同时提供 Web 控制台、CLI、IM 通道与定时任务，全部状态落在部署者自己的机器（默认 `~/.ydsz-worker/`），不依赖外部消息队列，控制面数据库默认 SQLite（可选 PostgreSQL）。

**Slogan**：会思考，能干活，陪企业成长的智能伙伴。

### 1.2 目标用户与场景

| 用户 | 场景 |
|------|------|
| 企业管理员 | 私有化部署、用户/权限、审计、TLS、备份 |
| 业务团队 | 多专家协作、知识库问答、日报周报自动化、跨实例桥接 |
| 开发者 | ACP 双向集成、CLI 脚本化、HTTP API 二次开发 |
| 运营/客服 | IM 接入客户群、知识库驱动自动答复 |

### 1.3 核心价值主张

- **会思考**：RAG 知识库 + 分层长期记忆，对话锚定私有数据。
- **能干活**：浏览器自动化、终端、远程桌面/手机、定时任务。
- **陪企业成长**：对话沉淀技能/专家，知识与配置持续增值。

### 1.4 关键特性速览

多用户多 Agent 专家团 ｜ MBTI 人格 ｜ AgentTeams（Beta）｜ 12 类 IM 通道与原生审批卡片 ｜ 定时任务 ｜ RAG 知识库（图谱在建）｜ OAuth+MCP 连接器（53 种）｜ 插件/技能/主题包/市场 ｜ 分层记忆与记忆共享 ｜ ACP 双向 / Host / 受管代理 ｜ MFA·Passkey·设备凭证 ｜ 用户组资源授权 ｜ 会话共享链接 ｜ 工作区 Git 与回合检查点 ｜ 浏览器/终端/远程桌面/远程安卓/电脑操控 ｜ Tailscale 组网 ｜ 远程备份 ｜ 可插拔工作区后端 ｜ Token 用量分析 ｜ CLI/HTTP API ｜ 桌面客户端与 PWA ｜ 跨实例 Bridge。

### 1.5 技术与运行形态

| 项 | 内容 |
|----|------|
| 语言/运行时 | Python 3.12+、asyncio 单进程（阻塞 I/O 走 `run_in_executor`） |
| Web | FastAPI + uvicorn；Scalar 文档 `/api/docs`（默认关闭） |
| Agent 运行时 | LangGraph（`ydsz-harness`）；模型路由/failover/配额 |
| 控制面 DB | SQLite (WAL) 或 PostgreSQL；`_schema_version` 水位（当前 32） |
| 前端 | React 18 + TypeScript + Vite + Ant Design |
| 上游组件 | ydsz-gateway 1.0.8 / ydsz-harness 1.0.16 / ydsz-memory 1.0.9 / ydsz-browser 1.0.1（版本矩阵见 [release-version-matrix.md](release-version-matrix.md)） |

---

## 2. 核心概念与架构

### 2.1 单进程模型

所有入口（Web UI / IM / Cron / WS）经进程内统一管线路由；启动时从控制面数据库重建全部运行时状态，无外部队列或中间件。重启安全。

### 2.2 统一消息管线

`IM/WS/CLI/Cron → InboundMessage(tenant_id=agent_id) → GlobalProcessor → ThreadRegistry 绑定会话 → HarnessAgent.stream（LangGraph）→ stream_project 投影为 MessageEvent → 历史归档/轨迹`

- 流式事件类型：`delta`（token）、`thinking_delta`（推理）、`tool_start/tool_end`（含本地化工具名与提示）、媒体事件、`completed`、`error`。
- 会话与线程：`session_key` 绑定 `threads`；支持 fork、上下文用量统计、历史版本化归档（legacy/v2 双段）与轨迹账本（trajectory_events）。
- 审批（HITL）：命中风险操作发 `hitl_required` 暂停图执行，等待人工决策后恢复。

### 2.3 Agent 运行时

- `HarnessAgent.workspace` 为 harness `BackendWorkspace`：内容文件统一传**工作区相对路径**，虚拟路径↔物理存储映射（本地/Docker/对象存储/bwrap）对宿主透明。
- 工具来源：内置工具目录、MCP（连接器网关）、技能、子智能体、ACP runner。
- 生命周期：create → seed（专家模板/SOUL/插件技能）→ start → reload → stop → delete。

### 2.4 控制面与数据面分离

控制面数据库只存元数据；专家内容文件在工作区后端（本地/Docker/COS/S3/PG）。附件落 `{workspace}/inbound/`，截图限制在 `{workspace}/outbound/screenshots`。

### 2.5 术语表

| 术语 | 含义 |
|------|------|
| 专家（Agent） | 用户创建的对话主体（kind=expert/team），拥有独立工作区、供应商、通道、Cron |
| 通道（Channel） | IM 平台适配，统一消息抽象 |
| 连接器（Connector） | OAuth/MCP 方式接入外部服务 |
| 技能（Skill）/ 技能包 | 注入专家的能力包（SKILL.md）/ 可分发包 |
| HITL | 人工审批，工具/命令执行前的显式批准 |
| Bridge | 跨实例 WS 隧道，浏览并使用对端专家 |
| 影子专家 | Bridge 对端专家在本机的只读投影（`bridge:{connection}:{agent}`） |

---

## 3. 功能需求

优先级：**P0**=可用性质变，缺失不可发布；**P1**=显著影响效率体验；**P2**=增强项。验证参考列为代码/端点/命令位置。

### 3.1 部署与运维（DEP）

| 编号 | 需求 | 优先级 | 验证参考 |
|------|------|--------|----------|
| DEP-01 | 安装：一键脚本（install.sh/ps1/bat）经 uv 在 `~/.ydsz-worker/` 建隔离环境；PyPI / Docker / 源码三种途径 | P0 | `scripts/install*`、`docker/docker-compose*.yml` |
| DEP-02 | 初始化向导：建库、JWT 密钥、首个管理员；支持向导密码、数据库连通性预检 | P0 | `POST /api/setup/{test-database,database,initial-admin,finish}`、`cli/commands/init.py` |
| DEP-03 | 运行：`ydsz-worker run` 前台启动，支持 host/port/SSL；可注册系统服务 | P0 | `cli/commands/run.py`、`launch.py` |
| DEP-04 | 升级：`ydsz-worker update` 检查/下载/替换 wheel，保留数据目录；自动迁移 | P1 | `api/routers/update.py`、`infra/setup/update*` |
| DEP-05 | 备份恢复：手动/自动备份（含配置、工作区、技能包、插件、知识库、会话），恢复前校验版本与驱动；自动远程备份到对象存储/WebDAV（`config.backup.remote_*`） | P0 | `cli/commands/backup.py`、`/api/admin/backup/*`、`infra/backup/remote/` |
| DEP-06 | 跨平台：Windows/macOS/Linux；CI 双平台门禁；POSIX-only 行为显式守卫 | P0 | `.github/workflows/ci-backend.yml`、AGENTS.md §7 |
| DEP-07 | 容器与编排部署：Compose（默认/国内镜像/Postgres/移动/集群）、Dockerfile、Helm chart（`ydsz`）；统一收敛到 `deploy/` | P1 | `deploy/docker/`、`deploy/helm/ydsz/` |
| DEP-08 | 远程备份：S3 / WebDAV provider、镜像索引与守卫（保留份数、空间/大小限制）、恢复前校验 | P1 | `infra/backup/remote/{providers,engine,guards,index,resolve}` |

### 3.2 用户、认证与权限（AUTH）

| 编号 | 需求 | 优先级 | 验证参考 |
|------|------|--------|----------|
| AUTH-01 | 本地登录：Argon2id 密码哈希；策略≥8 位且含字母+数字、黑名单、不得同旧密码 | P0 | `infra/users/password.py` |
| AUTH-02 | 登录保护：失败次数锁定 + 图形验证码 provider（reCAPTCHA 等）；成功即清零 | P0 | `api/routers/auth.py`、`infra/auth/captcha/` |
| AUTH-03 | JWT：HS256，TTL 默认 86400s；空闲超时（`idle_timeout_minutes`，依 `lat`）；滑动续期经 `X-Ydsz-Access-Token` 响应头下发 | P0 | `infra/auth/tokens.py`、`api/middleware/jwt_auth.py` |
| AUTH-04 | LDAP 目录登录：bind+provision+组允许列表+角色映射+节流 | P1 | `api/routers/auth_ldap.py`、`infra/auth/ldap/` |
| AUTH-05 | SSO：OIDC（discovery/PKCE/id_token）与 OAuth2（oidc/feishu/dingtalk/wecom）；登录/绑定/解绑（解绑需密码）；`sso_login_states` 防重放 | P1 | `auth_oidc.py`、`auth_oauth.py`、`infra/auth/sso/` |
| AUTH-06 | 邀请制注册：管理员生成邀请（角色/额度/次数上限/启停），兑换记录与 IP 限流；可预置默认专家与专家模板 | P1 | `api/routers/invites.py`、`user_invites*` / `user_invite_redemptions` |
| AUTH-07 | 用户与权限：启停、改密、解锁、重置密码、头像；用户组按八类资源（专家/知识库/连接器/模型/存储/插件/Bridge/技能包）可见性授权；统一 `user_may_access_agent` 访问闸门（HTTP 与记忆 MCP 共用） | P1 | `/api/users/*`、`/api/user-groups*`、`user_group*` / `resource_group_grant`、`infra/auth/agent_access.py` |
| AUTH-08 | 偏好：语言与会话偏好持久化 | P2 | `/api/preferences` |
| AUTH-09 | MFA / WebAuthn：登录后挑战（TOTP / Passkey / 恢复码三因子），`mfa_version` / `password_version` 绑定 JWT，reauth 短时令牌与管理员重置 | P1 | `POST /api/auth/mfa/*`、`/api/auth/passkey/login/*`、`infra/auth/mfa/` |
| AUTH-10 | 设备凭证：设备注册换取访问令牌，支持吊销与列表 | P2 | `api/routers/auth_device.py` |

### 3.3 专家与工作台（AGT）

| 编号 | 需求 | 优先级 | 验证参考 |
|------|------|--------|----------|
| AGT-01 | 专家 CRUD/生命周期：创建、启停、重载、删除、状态查询；名称/ID 唯一校验 | P0 | `/api/agents/*`、`AgentManager` |
| AGT-02 | 从模板创建：专家库目录 seed（SOUL/skills/配置），资源共享池与子智能体目录取用 | P0 | `POST /api/agents/from-expert/{id}`、`agents/experts/` |
| AGT-03 | 专家共享与发布：`is_shared` 同实例共享；发布为可安装专家（Slug 唯一） | P1 | `PATCH /api/agents/{id}`、`/api/experts/published` |
| AGT-04 | MBTI 人格：16 型模板、测试题、预览与应用到 SOUL | P1 | `/api/mbti/*`、`agents/persona/` |
| AGT-05 | AgentTeams（Beta）：协调者+成员专家（名册/工作区 manifest），经 inbox/turn 委派 | P1 | `/api/teams*`、`agents/teams/`、`harness/teams/` |
| AGT-06 | 工具配置：按专家启停工具与参数；`CRITICAL_TOOLS` 禁禁用 | P1 | `/api/agents/{id}/tool-settings`、`settings/tool_catalog.py` |
| AGT-07 | 运行配置：模型/provider 绑定、会话模式、runtime limits | P1 | `/agent-config`、`settings/runtime_limits.py` |
| AGT-08 | 主动关怀：按专家配置周期性主动触达 | P2 | `/api/agents/{id}/proactive-care`、`proactive_care_config` |
| AGT-09 | 受管 ACP 代理：`kind=managed` 的 ACP runner 专家（固定根工作区、简化 runtime、文件目标防护） | P2 | `/api/managed-agents`、`agents/managed.py` |

### 3.4 对话与消息（CHAT）

| 编号 | 需求 | 优先级 | 验证参考 |
|------|------|--------|----------|
| CHAT-01 | 实时对话：Web WS（`user_turn/ping/subscribe/steer.*`）与 SSE 双通道；流式 token/推理/工具事件 | P0 | `WS /api/agents/{id}/chat/ws`、`iter_turn_chunks` |
| CHAT-02 | 斜杠命令：`/help` 等注册命令，按来源（ui/im/cli/all）暴露目录 | P0 | `GET /api/slash/commands`、`gateway/slash/` |
| CHAT-03 | @ 提及：引用专家/子智能体/技能/连接器注入上下文 | P1 | `apply_mentions` |
| CHAT-04 | 附件：上传落 `{workspace}/inbound/`，类型/大小校验（`max_upload_mb`） | P0 | `/api/agents/{id}/upload`、`ATTACHMENT_*` 错误码 |
| CHAT-05 | 审批（HITL）：卡片审批/提问；策略 once/tool/all 会话级放行；过期失效；断线自动恢复 | P0 | `HitlApprovalCard/PolicyPicker`、`/api/chat/hitl/resume`、`hitl_pending` |
| CHAT-06 | 历史与会话：线程 CRUD、已读、fork、导出、上下文用量、历史迁移（legacy→v2） | P1 | `/api/agents/{id}/threads*`、`history/` |
| CHAT-07 | 轨迹：turn 级事件账本（stream/events/metrics/export），含回合事件与耗时，支持 `Last-Event-ID` 重连 | P1 | `.../trajectory[/stream|/export]`、`trajectory_events` |
| CHAT-08 | 辅助输入：`POST /api/chat/polish` 与统一文本助手 `POST /api/text/assist`（表单字段生成/润色，自动选模）、提问卡、计划就绪卡 | P2 | `chat/routes.py`、`api/routers/text_assist.py` |
| CHAT-09 | 会话共享：只读公开分享链接（创建/轮换/撤销），transcript 脱敏与条数上限 | P1 | `GET/POST/DELETE /api/agents/{id}/threads/{tid}/share`、`GET /api/shares/{share_id}`、`thread_shares` |
| CHAT-10 | 工作区版本控制：Git 状态/差异/日志/暂存/丢弃/提交（签名）；每轮文件检查点（汇总/最新/恢复）与中断续跑 `resume_turn` | P1 | `api/routers/workspace_git.py`、`file_checkpoints.py`、`infra/git/`、`agents/file_checkpoints.py` |

### 3.5 IM 通道（IM）

| 编号 | 需求 | 优先级 | 验证参考 |
|------|------|--------|----------|
| IM-01 | 12 类平台适配：飞书/钉钉/QQ/企微/微信 iLink/元宝/小艺/MQTT/Telegram/Discord/Slack/WhatsApp | P0 | `gateway/src/ydsz_gateway/channels/` |
| IM-02 | 统一抽象：`InboundMessage`/`MessageEvent`/`ContentPart`；文本/图片/视频/音频/文件；流式输出 | P0 | gateway README、`BaseChannel` |
| IM-03 | 通道管理：CRUD、连接测试、配置探测（probe）；二维码绑定（dingtalk/wecom/weixin）与机器人创建（feishu/yuanbao） | P0 | `/api/agents/{id}/channels*` |
| IM-04 | 约束与推送：限流/超时/输入状态；`push_text/push_content/push_to_all` | P1 | gateway `constraints`、`push_*` |
| IM-05 | 原生审批/提问卡片：飞书/钉钉/企微/QQ/Telegram 等卡片协议；回调元数据校验、问题序号防陈旧点击 | P1 | `gateway/hitl/`、`approval_prompt.py` |
| IM-06 | Slack/WhatsApp 新通道：Socket Mode / Events API；Cloud API / WAHA / Evolution | P1 | `channels/slack.py`、`channels/whatsapp.py`、前端表单 |
| IM-07 | 插件贡献通道：`/api/channels/plugin-kinds` 动态发现 | P2 | 插件目录约定 |

### 3.6 定时任务（CRON）

| 编号 | 需求 | 优先级 | 验证参考 |
|------|------|--------|----------|
| CRON-01 | 任务 CRUD、启停、立即执行（run-now）、历史（cron_runs） | P0 | `/api/agents/{id}/cron*` |
| CRON-02 | 触发类型：`interval:<秒>`、Unix 5 段 cron、`date:<ISO>`（一次性完成后自动 disable）、`agently:<connector>`（外部事件） | P0 | `cron/trigger.py` |
| CRON-03 | 任务类型：`text` / `agent` / `script`（脚本执行，路径策略与 lease）；会话复用或新开会话；运行历史（cron_runs） | P0 | `cron/task_type.py`、`cron/script_run.py`、`fresh_thread` |
| CRON-04 | 调度健壮性：APScheduler；misfire 宽限（周期 60s / 一次性 24h，schedule/close/miss）；失败审计 | P1 | `cron/manager.py`、`audit_log` |
| CRON-05 | 控制台可视化管理与示例（task_examples/welcome 卡） | P1 | `/tasks`、`/api/agents/{id}/cron/examples` |

### 3.7 知识库（KB）

| 编号 | 需求 | 优先级 | 验证参考 |
|------|------|--------|----------|
| KB-01 | 知识库 CRUD、默认库、成员共享与可见性 | P0 | `/api/knowledge-bases*`、`knowledge_base_members` |
| KB-02 | 文档：上传/文本/Web 抓取（source_url）、文件夹、预览、重命名、重建索引、删除 | P0 | `/{kb}/documents*`、`knowledge_documents` |
| KB-03 | 切块与嵌入：标题/段落切（默认 800/重叠 120）；本地 ONNX 或远程 embedding；OCR 选项 | P0 | `knowledge/chunk.py`、`embed.py`、`onnx_models` |
| KB-04 | 检索：向量+关键词 RRF 融合、rerank、图谱扩展、引用（citations） | P1 | `retrieve.py`、`graph_store.py`、`citations.py` |
| KB-05 | 前置依赖管理：能力开关、缺失依赖检测/提示重启 | P1 | `KNOWLEDGE_PREREQUISITES_*` 错误码 |
| KB-06 | 索引任务与限额：并发/超时配置、文档数/大小上限 | P1 | `knowledge/jobs.py`、`KNOWLEDGE_DOC_LIMIT` |
| KB-07 | 知识图谱（在建）：实体/关系抽取、图存储与画布浏览；检索期图谱扩展 | P2 | `knowledge/graph*.py`、`KnowledgeGraphModal`（后端 HTTP 端点待补齐，不计入已交付） |

### 3.8 连接器（CON）

| 编号 | 需求 | 优先级 | 验证参考 |
|------|------|--------|----------|
| CON-01 | 内置目录：53 种 kind（含 gitea / cnb / eastmoney-mxds / ragflow / wps-knowledgebase / open-computer-use），OAuth/MCP/自定义 Header/浏览器登录流；目录与详情 i18n | P1 | `connectors/catalog.json`、`/api/connectors/catalog` |
| CON-02 | OAuth 应用：授权 URL/换码/回调轮询；凭证加密存储 | P1 | `/api/connectors/oauth/*`、`connector_oauth_states` |
| CON-03 | MCP 网关：stdio/streamable_http 子进程与远程；工具清单刷新 | P1 | `infra/connectors/gateway/`、`/api/connectors/custom-mcp*` |
| CON-04 | 实例管理：CRUD、测试、刷新；与专家绑定（工具注入） | P0 | `/api/connector-instances*`、`agent_mcp/` |
| CON-05 | 反向 MCP 出口：把专家暴露为 MCP 服务（SSE/调用/关闭） | P2 | `/api/internal/mcp/{kind}/{instance_id}` |

### 3.9 插件、技能与市场（PLG）

| 编号 | 需求 | 优先级 | 验证参考 |
|------|------|--------|----------|
| PLG-01 | 插件：列表/安装(URL/ZIP)/启用配置/删除/重载；按专家启用工具；插件可声明前端 App（侧栏入口 + 沙箱页） | P1 | `/api/plugins*`、`/api/plugins/apps`、`cli plugin` |
| PLG-02 | 技能：按专家启用/禁用、复制/导入/导出、配置 | P0 | `/api/agents/{id}/skills*`、`cli skills` |
| PLG-03 | 技能包：CRUD、从 SkillHub 组装、包内技能增删、导出/复制策略/下载管控；包可标记 shared | P1 | `/api/skill-packages*` |
| PLG-04 | 统一市场：skill/expert/plugin/connector 四类搜索、分类、安装注册表与日志 | P1 | `/api/market*`、`market_*` 表 |
| PLG-05 | SkillHub：搜索、排行、安装（SSL 失败可诊断） | P2 | `infra/skills/skillhub_*` |
| PLG-06 | 主题包：ZIP 上传/预览/切换/删除，DB 持久化与 PostgreSQL 集群间同步；活动主题加载失败 503 兜底 | P2 | `/api/admin/themes*`、`infra/themes.py`、`control_files` |

### 3.10 记忆（MEM）

| 编号 | 需求 | 优先级 | 验证参考 |
|------|------|--------|----------|
| MEM-01 | 分层记忆：长期/情景/语义；checkpointer（CompactSqliteSaver）；随工作区迁移 | P1 | `ydsz_memory`、`memory/` 目录 |
| MEM-02 | 记忆管理面板：atoms/raw_events/entities/episodes/journal/candidates；统计（counts/growth/atom_kinds） | P1 | `/api/memory/*` |
| MEM-03 | 候选审核：promote/reject、deprecate/replace | P2 | `/api/memory/candidates*` |
| MEM-04 | 记忆瘦身：在线备份→去重→压缩→恢复；维护期间暂停发送；进度/结果展示 | P1 | `cli memory slim`、`infra/agents/memory/slim_control.py` |
| MEM-05 | 便携迁移：pack/adopt/doctor（跨实例/跨后端搬运） | P2 | `/api/memory/portable/*` |
| MEM-06 | 记忆存储维护：备份/恢复/检查/维护任务 | P2 | `/api/agents/{id}/memory/storage/*` |
| MEM-07 | 记忆共享：外部 MCP 客户端一次性码换取管理会话；spaces/tokens 发放/轮换/吊销；Codex 模型配置与记忆评审 | P2 | `/api/memory-sharing/*`、`/api/memory/mcp*`、`memory_sharing.py` |

### 3.11 ACP（ACP）

| 编号 | 需求 | 优先级 | 验证参考 |
|------|------|--------|----------|
| ACP-01 | 入站：`ydsz-worker acp --agent <id>` 提供 stdio ACP，独立进程读取本地状态 | P1 | `cli/commands/acp.py`、[acp.md](acp.md) |
| ACP-02 | 出站：全局/agent 级 Runner 配置（OpenCode/CodeBuddy/Claude Code/Codex 等），对话中委派；Host 探测/安装/探针提问 | P1 | `/api/acp*`、`/api/acp/{probe,ask,install}`、`settings/acp_host.py` |
| ACP-03 | 工具闸门：`acp_runner` 启用与工具开关 | P2 | `/api/agents/{id}/acp/tool` |

### 3.12 操控能力（CTRL）

| 编号 | 需求 | 优先级 | 验证参考 |
|------|------|--------|----------|
| CTRL-01 | 浏览器 AI+：CDP 会话、标签/书签、AI 面板、安装/卸载；录制回放与技能草稿生成 | P1 | `/api/browser/*`、`Control/RemoteBrowser` |
| CTRL-02 | 终端 AI+：PTY 多会话 + WS，AI 辅助执行；命令防护规则（tool_guard） | P1 | `/api/agents/{id}/terminal/ws`、`security/tool-guard` |
| CTRL-03 | 远程桌面：看屏/键鼠（desktop-stream WS）；会话数限制与采集失败提示 | P1 | `/api/desktop/*`、`DESKTOP_*` |
| CTRL-04 | 远程安卓：设备发现、ADB shell（WS）、agent 控制；能力开关（mobile backend：physical/redroid/emulator/none） | P2 | `/api/mobile/*`、`capabilities.mobile` |
| CTRL-05 | 文件系统工具：根/目录探测、mkdir/rename、bwrap/Docker 可用性确保 | P1 | `/api/filesystem/*` |
| CTRL-06 | 电脑操控：agent 级开关与状态/安装/权限/目标端点；宿主会话与 ocu 启动；内置技能 | P1 | `/api/computer-use/*`、`/api/agents/{id}/computer-use`、`infra/control/`、内置技能 `open-computer-use` |

### 3.13 设置、安全与运维（OPS）

| 编号 | 需求 | 优先级 | 验证参考 |
|------|------|--------|----------|
| OPS-01 | 模型管理：provider CRUD/测试/草稿测试/模型拉取；failover 与配额；Codex OAuth | P0 | `/api/admin/providers*` |
| OPS-02 | 语音：STT/TTS 配置与实时流（WS）；presets/active | P1 | `/api/voice/*` |
| OPS-03 | 媒体生成：火山 Ark 图像/视频设置与测试 | P2 | `/api/admin/media-generation*` |
| OPS-04 | Embedding/ONNX：目录、状态、配置、下载与激活 | P1 | `/api/onnx-models*` |
| OPS-05 | 存储后端：CRUD/探测/树/文件/下载/浏览；Docker scope 与卷剥离；本地/COS/S3/PG/TOS/CubeSandbox/E2B 兼容/WebDAV | P1 | `/api/admin/storage-backends*`、`omit_docker_volumes` |
| OPS-06 | TLS：ACME HTTP-01 签发/续期；域名/预检/状态 | P1 | `/api/admin/tls*`、`setup/tls/` |
| OPS-07 | 安全防护：全局策略、工具守卫规则、PII 脱敏、技能扫描、审计日志 | P0 | `/api/admin/security*` |
| OPS-08 | 可观测：指标计数、Prometheus 端点、Langfuse 与腾讯云 CLS 双后端、CLS 应用/API Key 管理与连通测试、用量统计/导出/分析 | P1 | `/api/admin/observability*`、`/api/usage/*`、`cli cls` |
| OPS-09 | 设置：时区、上传上限、HITL、能力开关、验证码、环境变量文件；App Config API 读写 `config.json`（表单/原始 JSON） | P0 | `/api/settings/*`、`/admin/app-config`、`/admin/app-config/raw`、`infra/app_config.py` |
| OPS-10 | 仪表盘：管理总览（用户/Agent/消息/运行指标）、健康检查 | P1 | `/api/admin/overview`、`/api/health` |
| OPS-11 | 决策引擎：settings/decision 与 Laya 集成（安装/启停） | P2 | `/api/settings/decision`、`/api/laya` |

### 3.14 跨实例 Bridge（BRG）

| 编号 | 需求 | 优先级 | 验证参考 |
|------|------|--------|----------|
| BRG-01 | 连接管理：probe（不落库）/create/connect/disconnect/list；凭证加密；重连退避 | P1 | `/api/bridge/*`、`bridge_connections` |
| BRG-02 | 单 WS 多路复用：HTTP 隧道 + turn 帧；中途 cancel/steer | P1 | `bridge/transport.py`、`peer_turn.py` |
| BRG-03 | 操作范围白名单：对端 agent 级读写 + composer 只读 + browser viewer/handoff；管理/认证/桥控制面仅本地 | P1 | `bridge/tunnel_policy.py` |
| BRG-04 | 安全：link-local 拒绝（SSRF 防护）、owner 鉴权、连接数/重名/自连限制 | P1 | `peer_auth.py`、`BRIDGE_*` 错误码 |

### 3.15 CLI（CLI）

| 编号 | 需求 | 优先级 | 验证参考 |
|------|------|--------|----------|
| CLI-01 | 24 个命令族：init/run/service/config/user/agent/chats/channel/cron/provider/models/skills/admin/captcha/memory/backup/bridge/acp/plugin/update/clean/completion/version/cls | P0 | `cli/registry.py` |
| CLI-02 | 三类传输：离线（本地库）、Attach（运行中 HTTP/WS）、Embedded（进程内启动）；管理员 `--user`/`--agent` 固定 | P0 | `cli/support/*` |
| CLI-03 | JSON 输出（`--json`）与机器可读进度 | P1 | 全局 `--json` |
| CLI-04 | 完成脚本（completion）、版本、清理 | P2 | `cli/*` |

### 3.16 HTTP API（API）

| 编号 | 需求 | 优先级 | 验证参考 |
|------|------|--------|----------|
| API-01 | REST + SSE/WebSocket 全覆盖；交互式文档 `/api/docs`（Scalar，默认关闭） | P0 | `api/app.py`、[api.md](api.md) |
| API-02 | 统一错误信封 `{error:{code,message,details}}`，消息按 Accept-Language 本地化（zh/en） | P0 | `infra/errors.py`、`api/app.py`（全局异常处理器） |
| API-03 | 鉴权：JWT 中间件 + 设置期 lockdown； ownership 校验（`_assert_agent_owner`，管理员绕过） | P0 | `api/deps.py`、`api/middleware/` |
| API-04 | 横切能力：限流/配额（token/agent）、二进制守卫、线程产物、reasoning/failover 中间件、统一 agent 访问闸门（owner/admin/共享可见） | P1 | `agents/middleware/`、`api/common/agent.py` |

> 完整端点矩阵与错误码以 [api.md](api.md) 为准；错误码全集定义在 `infra/errors.py`（197 个 ErrorCode）。

### 3.17 控制台（UI）

| 编号 | 需求 | 优先级 | 验证参考 |
|------|------|--------|----------|
| UI-01 | 对话页：流式、附件、斜杠菜单、@ 提及、审批卡、Dock 多标签面板、Git 审阅面板、单轮文件改动卡、记忆维护/历史迁移横幅、轨迹检查器、知识引用条 | P0 | `pages/Chat` |
| UI-02 | 专家与团队：my/teams/library/market 四 Tab；创建向导、发布模板、搜索；受管 ACP 代理（ManagedDrawer） | P0 | `pages/Experts` |
| UI-03 | 个性化聚合页：Skills/Subagents/Tools/Plugins/MBTI/Memory/Channels 七 Tab | P1 | `pages/Agent/*` |
| UI-04 | 控制台：CronJobs、Workbench（终端/浏览器）、RemoteBrowser、RemoteDesktop、RemoteAndroid、Terminal、TokenUsage | P1 | `pages/Control` |
| UI-05 | 设置：Models/Voice/Media/Embedding/AI 搜索；安全六 Tab（HITL/文件系统/PII/工具守卫/技能扫描/审计）；高级六 Tab（环境变量/可观测/备份/HTTPS/验证码/更新）；管理（用户/存储/插件/共享模型）；账户安全抽屉与 Webauthn 设置 | P1 | `pages/Settings`、`Admin` |
| UI-06 | 知识库（含图谱画布）、技能包、市场、受邀注册、设置向导六步、登录（本地+SSO/Passkey）、会话分享落地页、插件 App 沙箱页、PWA 调试 | P1 | 对应 pages |
| UI-07 | 主题与品牌：令牌化主题、多调色板、深色侧栏恒定、主题包管理（上传/预览/切换/集群同步）、图标体系刷新、PWA（manifest/SW/离线页） | P2 | `styles/theme-vars.css`、`icon-vars.css`、`themePalettes.ts`、`pages/Admin/Plugins/ThemesPanel.tsx` |

### 3.18 桌面端、移动端与官网（CLT）

| 编号 | 需求 | 优先级 | 验证参考 |
|------|------|--------|----------|
| CLT-01 | 桌面客户端：Wails v3 壳 + 便携运行时（只升不降、升级前自动备份）、托盘/设置窗/拖入/防休眠 | P1 | `desktop/`、`.github/workflows/ydsz-desktop.yml` |
| CLT-02 | 移动端：响应式 + PWA；远程手机 API（设备发现/agent 控制）；宿主探针实现已移除，能力由 `capabilities.mobile.enabled` 控制（默认关闭） | P2 | `/api/mobile/*`、`capabilities.mobile` |
| CLT-03 | 官网：首页/文档/更新日志/贡献/市场五页，GitHub Pages 部署 | P2 | `website/`、`.github/workflows/deploy.yml` |
| CLT-04 | Tailscale 组网：管理员 opt-in，租约与守护进程托管（迁移 031） | P1 | `/api/tailscale/*`、`infra/tailscale/`、内置插件 |

### 3.19 规划中 / 预留能力（RSV）

> 以下能力**尚未随本版形成完整闭环**，不计入已交付需求，避免误读。

| 编号 | 说明 |
|--------|------|
| RSV-01 | 知识图谱闭环：抽取 / 图存储 infra 与前端画布已就绪，但 HTTP 端点（`/knowledge-bases/{id}/graph*`、`graph-options`、`rerank-options`）尚未接线，画布调用会 404 |
| RSV-02 | 远程手机宿主实现：`/api/mobile/*` 保留，但 `infra/mobile` 宿主探针包已移除；需新后端接入后 `capabilities.mobile.enabled` 才有实际能力（默认关闭） |
| RSV-03 | 原生移动端 App：仅 PWA / 响应式，无独立 App |
| RSV-04 | 上游待移植长尾：知识库父子段索引等增强（见 [octop-upstream-port-plan.md](octop-upstream-port-plan.md)）；MFA/Passkey、会话分享、Tailscale、电脑操控已完成并关闭 |

---

## 4. 非功能需求

| 维度 | 要求 |
|------|------|
| 部署形态 | 单进程、无外部队列；一条命令启动控制台/CLI/IM/Cron |
| 数据主权 | 全部状态在 `~/.ydsz-worker/`；控制面可选 PostgreSQL |
| 跨平台 | macOS / Linux / Windows；CI 双平台；POSIX-only 行为显式守卫 |
| 国际化 | 仅 zh/en（en 兜底）；解析序：用户偏好 → Accept-Language → metadata → 渠道提示（IM 默认 zh，telegram→en）→ 默认 |
| 时区 | 一律取服务器 `default_timezone`；前端用 `useServerTimezone()` 与 `formatMessageTime` 系列 |
| 安全 | Argon2id、JWT、登录锁定/验证码、MFA（TOTP/WebAuthn/恢复码）、设备凭证、HITL 审批、Shell 防护、PII 脱敏、共享资产防护、供应商删除保护、Bridge SSRF 拦截 |
| 性能 | LLM 等待型负载 asyncio 扇出；`(agent,thread)` 串行锁；阻塞 I/O 走 `run_in_executor` |
| 可观测 | 进程内指标、审计日志、用量统计与分析、Prometheus 端点、Langfuse / 腾讯云 CLS、健康检查 |
| 升级迁移 | `_schema_version` 水位 + 幂等 helper；未发布变更折叠进当前迁移号；`update` 保留数据目录 |
| 质量基线 | `make all`（format/lint/typecheck/test，后端 607 个 pytest 文件）；前端 `tsc -b` + vitest（298 个测试文件）；i18n 键对齐测试 |

---

## 5. 数据模型概览

控制面 SQLite/PostgreSQL 共用 schema；编号迁移对（`.sql` + `.pg.sql`），`_schema_version` 水位 **32**（迁移 023–032 已交付用户组、MFA、邀请兑换、用量历史保留、连接器凭证租约、知识库 source_url、回合结果等）。

| 域 | 代表表 |
|----|--------|
| 用户治理 | `users`、`user_role`、`user_group(_member)`、`resource_group_grant`、`user_invites(_redemptions)`、`profile_avatars`、`control_files`、`user_totp`/`user_webauthn_credentials`/`user_recovery_codes`/`auth_challenges` |
| 专家/团队 | `agents`（kind=expert/team/managed）、`published_experts`、`teams` 相关、`subagents` 目录（源码） |
| 供应商/模型 | `providers`、`voice_providers`、`storage_backends` |
| 通道/任务 | `channels`、`cron_jobs`、`cron_runs`、`hitl_pending` |
| 会话/历史 | `threads`、`sessions`、`thread_messages`、`thread_history_projection`、`trajectory_events`、`documents/segments/turns/bodies`、`thread_shares` |
| 连接器 | `connectors`、`connector_oauth_states` |
| 知识库 | `knowledge_bases`、`knowledge_base_members`、`knowledge_documents` |
| 技能/插件/市场 | `skill_packages`、`market_items`、`market_install_registry/log`、`market_search_cache` |
| Bridge | `bridge_connections` |
| 运维 | `usage_log`、`audit_log`、`settings`、`secrets`、`proactive_care_config`、`care_push_records`、`tailscale_runtime`（预留） |

资源表约定：整型代理主键 + 字符串公开 ID（ULID/短 ID）；未发布变更折叠进当前迁移号（见 AGENTS.md §7）。

---

## 6. 版本与路线图

- **当前版本**：v0.5.261223；**上一版本**：v0.4.261223。
- **已完成**：资源共享池、专家共享、PC 客户端、12 类 IM 通道、原生审批卡片、Slack/WhatsApp、共享资产防护、供应商删除保护、MFA/Passkey/设备凭证、用户组授权、会话共享、工作区 Git 与检查点、主题包/插件 App、Token 用量分析、记忆共享、ACP Host/受管代理、腾讯云 CLS、连接器 53 种、电脑操控、Tailscale、远程备份、`deploy/` 部署包、聊天会话模式、Windows 服务、电脑操控守卫。
- **进行中**：知识图谱闭环（HTTP 端点待补齐）、AgentTeams（Beta）。
- **规划中**：自进化能力、企业知识大脑、Plugin Marketplace、对话式控制面、云边端一体、原生移动端 App。

---

## 7. 验收与质量基线

- 发布前：后端 `make all` 绿（607 个 pytest 文件）；前端 `cd dashboard && npx tsc -b`；UI 改动跑 vitest（298 个测试文件）；i18n 改动跑 `uv run pytest tests/unit/i18n -q`。
- API 变更同步 [api.md](api.md) 并在 `/api/docs` 抽查可读性。
- 文档与代码交叉一致：版本号、schema 水位、通道/连接器/命令清单、测试基线以仓库现状为准。

---

## 8. 附录

### A. 错误码分类（全量见 `infra/errors.py`）

认证（AUTH_FAILED/TOKEN_EXPIRED/LOGIN_LOCKED/SETUP_*）、MFA（MFA_*/WEBAUTHN_*）、用户（USERNAME_TAKEN/USER_DISABLED/INVITE_*/PASSWORD_*）、Agent（AGENT_NOT_FOUND/AGENT_BUSY/AGENT_NAME_TAKEN/AGENT_ID_*）、供应商（PROVIDER_*/CODEX_OAUTH_*）、通道（CHANNEL_*）、连接器（CONNECTOR_*）、Bridge（BRIDGE_*）、Cron/Slash、附件（ATTACHMENT_*）、知识库（KNOWLEDGE_*）、技能（SKILL_*/SKILLHUB_*）、Voice、TLS、工作区（WORKSPACE_*）、存储（STORAGE_*）、备份（BACKUP_*）、配额（TOKEN_QUOTA_EXCEEDED/AGENT_QUOTA_EXCEEDED）、团队（TEAM_*）、插件（PLUGIN_*）、Git/检查点（GIT_*/CHECKPOINT_*）、应用配置（APP_*/CONFIG_*）、桌面（DESKTOP_*）、头像（AVATAR_*）。合计 197 个 ErrorCode；统一响应体 `{"error":{code,message,details}}`。

### B. 参考

- [README_CN.md](../README_CN.md) ｜ [README.md](../README.md) ｜ [CHANGELOG.md](../CHANGELOG.md)
- [architecture.md](architecture.md) ｜ [api.md](api.md) ｜ [cli.md](cli.md) ｜ [configuration.md](configuration.md)
- [release-version-matrix.md](release-version-matrix.md) ｜ [agent-backend-file-io.md](agent-backend-file-io.md)
- [acp.md](acp.md) ｜ [bridge.md](bridge.md) ｜ [user-guide.md](user-guide.md) ｜ [connectors.md](connectors.md)
