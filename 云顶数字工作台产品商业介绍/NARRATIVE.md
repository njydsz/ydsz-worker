# 内容大纲 · 云顶数字工作台（Ydsz Worker）产品商业介绍

## 简要说明

- 主题：云顶数字工作台（Ydsz Worker）产品商业介绍——面向企业客户决策层、技术评审、渠道/生态合作伙伴与内部/融资沟通的全景介绍。
- 核心目标：让观众理解「开源自托管企业级 AI 助手平台」的定位与能力边界，形成采购/合作意向，并认可产品方向与团队。
- 使用方式：现场路演或会议介绍为主，兼顾独立阅读；信息密度中高（用户要求 38 页以上）。
- 页数：42 页（含封面、目录与结束页）。语言：中文。
- 视觉基调：赤陶商务——取自项目设计系统品牌主色 Ember 暖红 #E2472E，辅以暖中性色与一点青绿点缀；稳重、可信、有进取感。
- 素材忠实度：以仓库 README_CN.md、PRD v0.4.261223、CHANGELOG.md、docs/ 专题文档与代码事实为准；不引入外部市场数据，不做无依据的量化承诺。
- 状态：**已确认**（2026-12-23，用户回复「确认」；范围、页数与顺序不再变动，除非用户后续要求调整）。

## 页面

### 01 封面
- kind: cover
- id: cover
- title: 云顶数字工作台
- content: 主标：云顶数字工作台 / Ydsz Worker；副标：产品商业介绍；Slogan：会思考，能干活，陪企业成长的智能伙伴；辅助信息：v0.4.261223 · 2026 年 12 月 · 开源 · MIT · 自托管企业级 AI 助手平台。

### 02 目录
- kind: contents
- id: contents
- title: 目录
- content:
  一、命题：企业需要什么样的 AI 伙伴
  二、产品全景：单进程，全入口
  三、核心能力：从对话到干活
  四、技术底座与安全可信
  五、部署、交付与二次开发
  六、路线图与生态合作

### 03 章节页 · 一
- kind: section
- id: sec-proposition
- title: 一、命题：企业需要什么样的 AI 伙伴
- content: 章节导语：AI 助手在企业里「能用」和「好用、敢用、长期用」之间，还隔着三道门槛。

### 04 三重张力
- id: enterprise-tensions
- title: 企业 AI 落地面临三重张力
- content:
  数据主权 ↔ 云端便利：对话、文档与凭证要不要出域，是许多企业的第一道红线。
  只会回答 ↔ 需要干活：能聊天不等于能执行，业务要的是操作浏览器、终端与桌面。
  一次配置 ↔ 长期沉淀：助手是否越用越懂企业，知识与技能能否随业务积累增值。
  页面底部注明：本页为产品定位观察，非第三方统计。
- comment: 避免写成行业数据页；这是产品立论页，语气自信但不夸大。

### 05 产品定位
- id: positioning
- title: 定位：开源自托管的企业级 AI 助手平台
- content:
  一句话：单进程同时提供 Web 控制台、CLI、IM 通道与定时任务，全部状态留在部署者自己的机器上（默认 ~/.ydsz-worker/）。
  三个价值支点：
  会思考——RAG 知识库 + 分层长期记忆，对话锚定私有数据。
  能干活——浏览器自动化、终端、远程桌面、定时任务，不止于聊天。
  陪企业成长——对话沉淀技能与专家，知识库与专家配置持续增值。
  设计原则：对话即操作，配置即能力，数据完全留存在本地。
- sources: README_CN.md §亮点/概述；docs/Ydsz Worker 产品需求文档.md §1.3。

### 06 目标用户与场景
- id: users-scenarios
- title: 四类用户，六种高价值场景
- content:
  | 用户 | 典型场景 |
  | 企业管理员 | 私有化部署、用户与权限、审计、TLS、备份 |
  | 业务团队 | 多专家协作、知识库问答、日报周报自动化、跨实例桥接 |
  | 开发者 | ACP 双向集成、CLI 脚本化、HTTP API 二次开发 |
  | 运营/客服 | IM 接入客户群、知识库驱动自动答复 |
  场景举例：智能客服、自动化运营、编程助手、知识管理、个人助理、远程办公。
- sources: PRD §1.2；README_CN.md「你能用它做什么」。

### 07 上游关系与开源承诺
- id: upstream-opensource
- title: 基于 Octop 开源生态，跟随上游同步
- content:
  云顶数字工作台基于 Tencent Octop（MIT）开源生态构建，在其核心之上扩展企业场景能力与中英双语打磨。
  当前对齐的上游组件版本：
  ydsz-gateway 1.0.8（IM 通道）｜ydsz-harness 1.0.16（Agent 运行时）｜ydsz-memory 1.0.9（记忆）｜ydsz-browser 1.0.1（浏览器自动化）。
  承诺：Octop 及其子组件每次发布正式版，本项目跟进对齐；不做脱离上游的独立分叉。
  许可：MIT License。
- sources: README_CN.md「与 Octop 的关系」；docs/release-version-matrix.md。

### 08 章节页 · 二
- kind: section
- id: sec-overview
- title: 二、产品全景：单进程，全入口
- content: 一个进程，把 Web、CLI、IM、定时任务与全部领域能力装进同一个可安装包。

### 09 架构总览
- id: architecture
- title: 四层架构，单进程交付
- content:
  Surface：Dashboard（React）｜CLI（Click）｜HTTP API。
  API 层：FastAPI 路由，WS / SSE / JSON。
  Domain 层：AgentManager｜Gateway｜GlobalProcessor｜CronManager｜UserManager｜SharedServices。
  Reusable libs：LangGraph｜IM Channel Gateway｜Memory｜Browser。
  Storage：SQLite（WAL，默认）或 PostgreSQL 控制面 + 文件工作区。
  关键特征：无外部队列、无中间件；重启后整个状态从控制面数据库重建。
- representation: 分层堆叠图，右侧标注「单进程」竖向条带。
- sources: docs/architecture.md §1–2。

### 10 统一消息管线
- id: message-pipeline
- title: 所有入口共用一条消息处理管线
- content:
  IM / WS / CLI / Cron → InboundMessage（tenant_id = agent_id）→ GlobalProcessor → ThreadRegistry 绑定会话 → HarnessAgent.stream（LangGraph）→ stream_project 投影为 MessageEvent → 历史归档与轨迹账本。
  流式事件：delta（token）、thinking_delta（推理）、tool_start / tool_end（本地化工具名与提示）、媒体事件、completed、error。
  会话与线程：session_key 绑定 threads；支持 fork、上下文用量统计、版本化历史归档与轨迹账本。
  审批（HITL）：命中风险操作发 hitl_required 暂停执行，等待人工决策后恢复。
- representation: 横向管线图，右侧分叉出「历史 / 轨迹 / 审批」三条支线。
- sources: PRD §2.2；docs/architecture.md §3。

### 11 核心概念术语表
- id: glossary
- title: 先统一语言：八个核心概念
- content:
  专家（Agent）——用户创建的对话主体，拥有独立工作区、供应商、通道与 Cron。
  通道（Channel）——IM 平台适配，统一消息抽象。
  连接器（Connector）——以 OAuth / MCP 方式接入外部服务。
  技能 / 技能包——注入专家的能力包（SKILL.md）/ 可分发包。
  HITL——工具或命令执行前的人工审批。
  Bridge——跨实例 WS 隧道，浏览并使用对端专家。
  影子专家——Bridge 对端专家在本机的只读投影。
  主题包——控制台视觉主题的分发与切换单元。
- sources: PRD §2.5。

### 12 使用入口矩阵
- id: entry-matrix
- title: 一个平台，六种使用入口
- content:
  Web 控制台——对话、专家/团队、连接器、通道、定时任务、知识库、插件、设置。
  桌面客户端——Windows / macOS / Linux 原生应用（Wails v3）。
  CLI——ydsz-worker run / chats / acp 等 24 个命令族。
  HTTP / SSE / WebSocket API——完整程序化访问能力。
  远程桌面——控制台内实时看屏与键鼠操控。
  移动端——响应式 Web + PWA；远程手机 API 能力开关默认关闭。
- sources: README_CN.md「使用入口」；PRD CLT-01/02。

### 13 章节页 · 三
- kind: section
- id: sec-capabilities
- title: 三、核心能力：从对话到干活
- content: 从专家团、IM 通道到浏览器与桌面操控——能力按「能对话、能接入、能执行、能沉淀」排布。

### 14 多用户多 Agent 专家团
- id: multi-agent
- title: 一人管理，多人共用：专家团体系
- content:
  每位用户可创建多个专家，各自拥有独立工作区、供应商、通道与定时任务。
  生命周期：create → seed（专家模板 / SOUL / 插件技能）→ start → reload → stop → delete。
  MBTI 人格：16 种人格模板 + 互动测试，可为每个 Agent 赋予鲜明性格。
  专家库：内置 30+ 专家模板，覆盖研发、运营、法务、设计、数据分析、供应链等场景；支持同实例共享与发布为可安装专家。
  访问闸门：统一 user_may_access_agent 校验 owner / admin / 共享可见性，HTTP 与记忆 MCP 共用。
- sources: PRD AGT-01~04、AUTH-07；README_CN.md「专家」。

### 15 AgentTeams（Beta）
- id: agent-teams
- title: AgentTeams：协调者调度专家协作
- content:
  形态：协调者 + 成员专家（名册 / 工作区 manifest），经 inbox / turn 委派任务。
  机制：@Agent 与 ask_agent 经 harness TeamManager（InboxManager + GlobalProcessor）流转；Ydsz 侧实现 TeamProcessor，回复落回父线程检查点并推送到控制台 / IM。
  用户入口：控制台 AgentTeams 页 + 对话内 @ 提及。
  状态：Beta，仍在演进。
- sources: PRD AGT-05；docs/agent-interop-mailbox.md、agent-call-agent.md、expert-teams.md。

### 16 对话体验
- id: chat-experience
- title: 面向执行的对话体验
- content:
  流式输出：WebSocket 推送 token / 推理 / 工具事件，支持轮中发送斜杠命令与 /compact。
  斜杠命令：/help 等注册命令，按来源（ui / im / cli / all）暴露目录。
  @ 提及：引用专家 / 子智能体 / 技能 / 连接器注入上下文。
  审批（HITL）：卡片审批与提问卡，策略 once / tool / all 会话级放行；过期失效，断线自动恢复。
  轨迹与续跑：turn 级事件账本支持 Last-Event-ID 重连；中断后可 resume_turn 续跑。
- sources: PRD CHAT-01~07；README_CN.md 功能特性。

### 17 IM 通道矩阵
- id: im-channels
- title: 12 类 IM 平台，一套统一抽象
- content:
  | 通道 | 所需凭证 |
  | 飞书 | App ID、App Secret |
  | 钉钉 | App Key、App Secret |
  | 企业微信 | Corp ID、Agent Secret |
  | QQ | Bot AppID、Token |
  | 微信 | 扫码绑定 / 账号凭证 |
  | 元宝 / 小艺 | 平台机器人凭证 |
  | MQTT | Broker 连接配置 |
  | Telegram | Bot Token |
  | Discord | Bot Token（需 Message Content Intent） |
  | Slack | Bot / App-Level Token（Socket Mode 或 Events API） |
  | WhatsApp | Cloud API 凭证 / WAHA / Evolution |
  统一抽象：InboundMessage / MessageEvent / ContentPart，支持文本、图片、视频、音频、文件与流式输出；飞书/钉钉/企微/QQ/Telegram 等支持原生审批与提问卡片。
- sources: PRD IM-01~06；README_CN.md「支持的通道」；gateway/src/ydsz_gateway/channels/。

### 18 定时任务
- id: cron
- title: 主动定时任务：让助手自己开工
- content:
  触发类型：interval:<秒> ｜ Unix 5 段 cron ｜ date:<ISO>（一次性完成后自动停用）｜ agently:<connector>（外部事件）。
  任务类型：text（直接推送）/ agent（跑 AI 后推送）/ script（脚本执行，路径策略与 lease）。
  调度健壮性：APScheduler；misfire 宽限（周期 60s / 一次性 24h）；失败写入审计日志。
  管理：控制台可视化 Cron 管理与示例；支持立即执行（run-now）与历史记录。
- sources: PRD CRON-01~05；README_CN.md。

### 19 RAG 知识库
- id: knowledge-base
- title: 知识库：让回答锚定私有语料
- content:
  语料来源：文档上传、文本、Web 抓取（source_url）、文件夹；支持同实例成员共享与可见性。
  切块与嵌入：标题/段落切分（默认 800，重叠 120）；本地 ONNX 或远程 embedding；OCR 选项。
  检索：向量 + 关键词 RRF 融合、rerank、引用（citations）；索引并发与限额管理。
  知识图谱（在建）：实体/关系抽取、图存储与前端画布已就绪，HTTP 端点待补齐，暂不计入已交付。
- sources: PRD KB-01~07；README_CN.md「知识库」。

### 20 分层记忆
- id: memory
- title: 分层记忆：越用越懂你的助手
- content:
  三层记忆：长期 / 情景 / 语义；checkpointer 使用 CompactSqliteSaver，随工作区迁移。
  管理面板：atoms / raw_events / entities / episodes / journal / candidates 与统计视图。
  候选审核：promote / reject、deprecate / replace；记忆瘦身：在线备份 → 去重 → 压缩 → 恢复。
  便携迁移：pack / adopt / doctor 跨实例、跨后端搬运。
  记忆共享：外部 MCP 客户端经一次性码换取管理会话，spaces/tokens 发放、轮换与吊销。
- sources: PRD MEM-01~07；docs/memory-slim.md。

### 21 操控能力矩阵
- id: control-matrix
- title: 从浏览器到桌面：能动手做事
- content:
  | 能力 | 说明 |
  | 浏览器 AI+ | 基于 Chromium 的 CDP 会话：标签/书签、AI 面板、录制回放与技能草稿生成 |
  | 终端 AI+ | 浏览器内交互式 Shell（PTY 多会话 + WS），AI 辅助执行与排障，命令防护规则 |
  | 远程桌面 | 控制台内实时看屏与键鼠操控，跨 Linux / Windows / macOS |
  | 远程安卓 | 设备发现、ADB shell、agent 控制（能力开关默认关闭） |
  | 电脑操控 | agent 级开关；宿主会话与 ocu 启动；内置技能 open-computer-use |
  文件系统工具：根/目录探测、mkdir/rename，bwrap/Docker 可用性确保。
- sources: PRD CTRL-01~06；README_CN.md。

### 22 ACP 双向集成
- id: acp
- title: ACP：与 IDE / 终端 AI 双向协作
- content:
  入站：ydsz-worker acp --agent <id> 为你的 Agent 提供 stdio ACP 服务，供 Zed、OpenCode 等外部工具调用。
  出站：在控制台配置 Runner（按用户全局），为 Agent 启用 acp_runner 后在对话中委派任务。
  内置出站 Runner：OpenCode、CodeBuddy、Claude Code、Codex。
  配套：ACP Host 探测/安装主机 CLI 并发送探针提问；受管 ACP 代理（kind=managed，固定根工作区、简化 runtime）。
- sources: PRD ACP-01~03；docs/acp.md。

### 23 Connector 生态
- id: connectors
- title: 53 种连接器，一键接入外部服务
- content:
  | 分类 | 数量 | 代表 |
  | 知识 | 10 | 腾讯 IMA、Notion、OpenAlex、语雀、WeKnora、RAGFlow、WPS 知识库 |
  | 办公 | 10 | 腾讯文档、腾讯会议、飞书 CLI、企业微信 CLI、钉钉 CLI、金山文档 |
  | 效率 | 8 | 滴答清单、Google Workspace、Microsoft 365、腾讯问卷 |
  | 专业 | 8 | 企查查、天眼查、北大法宝、Tushare、东方财富妙想、Gitea、CNB |
  | 出行/媒体 | 9 | 滴滴、携程问道、美团旅游、百度地图、腾讯新闻、RSS |
  | 项目/协作 | 4 | Jira、TAPD、Linear、Slack |
  | 开发/设计/自动化/自托管 | 4 | GitHub、Figma、Zapier/Make、Dify |
  接入方式：OAuth2、API Key、自定义 Header、浏览器登录流；MCP 模式覆盖 remote / gateway / internal。凭证加密存储，支持反向 MCP 出口。
- sources: src/ydsz/infra/connectors/catalog.json（53 条）；docs/connectors.md；PRD CON-01~05。
- comment: 分类计数来自 catalog.json 实际统计，共 53 条，与 PRD 一致。

### 24 插件与扩展体系
- id: plugins-market
- title: 插件、技能包与统一市场
- content:
  插件：安装（URL / ZIP）、启用配置、删除、重载；可按专家启用工具；插件可声明前端 App（侧栏入口 + 沙箱页）。内置示例插件 9 个。
  技能 / 技能包：按专家启用与禁用、复制 / 导入 / 导出；技能包支持从 SkillHub 组装、shared 标记与下载管控。
  统一市场：skill / expert / plugin / connector 四类搜索、分类与安装注册表、日志。
  SkillHub：搜索、排行与安装（SSL 失败可诊断）。
  主题包：ZIP 上传、预览、切换、删除，DB 持久化并在 PostgreSQL 集群间同步。
- sources: PRD PLG-01~06；plugins/ 目录。

### 25 跨实例 Bridge
- id: bridge
- title: Bridge：把另一台工作台变成同事
- content:
  能力：probe（不落库）/ create / connect / disconnect / list；浏览并使用对端专家。
  传输：单 WebSocket 多路复用，HTTP 隧道 + turn 帧，支持中途 cancel / steer。
  安全边界：操作范围白名单（对端 agent 级读写 + composer 只读 + browser viewer/handoff）；link-local 拒绝（SSRF 防护）、owner 鉴权、连接数/重名/自连限制。
- sources: PRD BRG-01~04；docs/bridge.md。

### 26 工作区版本控制与会话共享
- id: workspace-git
- title: 像管代码一样管助手的工作区
- content:
  Git 集成：状态、差异、日志、暂存、丢弃、提交（支持签名）；聊天内提供 Git 审阅面板与单轮文件改动卡片。
  回合检查点：每轮文件检查点（汇总 / 最新 / 恢复），中断后可 resume_turn 续跑。
  会话共享：只读公开分享链接（创建 / 轮换 / 撤销），transcript 脱敏与条数上限，配公开落地页。
- sources: PRD CHAT-09、CHAT-10；README_CN.md。

### 27 章节页 · 四
- kind: section
- id: sec-trust
- title: 四、技术底座与安全可信
- content: 企业敢不敢用，取决于账号、权限、数据与审计是否经得起审查。

### 28 技术栈总览
- id: tech-stack
- title: 现代化的全栈技术选型
- content:
  | 层级 | 技术 |
  | 语言 | Python 3.12+（asyncio 单进程） |
  | Web | FastAPI + uvicorn |
  | Agent 运行时 | LangGraph（ydsz-harness） |
  | 控制面数据库 | SQLite（WAL，默认）或 PostgreSQL |
  | 前端 | React 18 + TypeScript + Vite + Ant Design |
  | 调度 | APScheduler |
  | 协议 | agent-client-protocol（ACP） |
  | 构建与质量 | hatchling · ruff · mypy · pytest |
- sources: README_CN.md「核心技术」；PRD §1.5。

### 29 账号安全体系
- id: auth-security
- title: 从密码到 Passkey 的账号安全
- content:
  本地登录：Argon2id 哈希；策略≥8 位且含字母+数字、黑名单、不得同旧密码。
  登录保护：失败次数锁定 + 图形验证码；成功即清零。
  JWT：HS256，TTL 默认 86400s；空闲超时；滑动续期经 X-Ydsz-Access-Token 下发。
  MFA / WebAuthn：登录后挑战支持 TOTP / Passkey / 恢复码三因子；reauth 短时令牌与管理员重置。
  设备凭证：设备注册换取访问令牌，支持吊销与列表。
  目录与 SSO：LDAP 目录登录；OIDC / OAuth2（含飞书、钉钉、企业微信）；防重放。
- sources: PRD AUTH-01~10；README_CN.md「安全与隐私」。

### 30 权限与审计
- id: authorization-audit
- title: 资源级授权与全程审计
- content:
  用户组：按八类资源（专家 / 知识库 / 连接器 / 模型 / 存储 / 插件 / Bridge / 技能包）做可见性授权。
  统一闸门：user_may_access_agent 同时服务 HTTP 与记忆 MCP；管理员绕过有明确规则。
  共享资产防护：非所有者读取/下载技能、提示词、配置或打包产物会被拒绝。
  运行安全：PII 脱敏、Shell 命令防护规则、高风险工具审批、技能扫描、审计日志。
- sources: PRD AUTH-07、OPS-07；README_CN.md。

### 31 数据控制与合规
- id: data-control
- title: 数据在哪里，谁说了算
- content:
  本地优先：配置、对话、工作区与凭证均存储在 ~/.ydsz-worker/。
  控制面 / 数据面分离：控制面只存元数据；专家内容文件在工作区后端（本地 / Docker 沙箱 / PostgreSQL / COS / S3 / TOS / WebDAV / E2B 兼容等），与控制面数据库分离。
  传输安全：ACME HTTP-01 签发与续期，域名预检与状态可查。
  备份：本地导出/恢复 + 自动远程备份（S3 / WebDAV，保留份数与空间/大小守卫，恢复前校验）。
  无厂商锁定：可自由切换 LLM 供应商、存储后端与 IM 通道。
- sources: PRD DEP-05/08、OPS-05/06；README_CN.md。

### 32 可观测与用量分析
- id: observability
- title: 看得见运行，也算得清成本
- content:
  指标：进程内指标计数、Prometheus 端点、健康检查。
  追踪：Langfuse 与腾讯云 CLS 双后端；CLS 应用/API Key 管理与连通测试。
  用量分析：usage_log 重建，后台 LLM 调用计入；TokenUsage 提供总览 / 趋势 / 日历 / 台账 / 会话 / 上下文健康分视图；删除 agent 或用户后历史仍保留。
  审计：audit_log 记录关键操作；配额（token/agent）与限流。
- sources: PRD OPS-08、API-04；CHANGELOG 0.3.261223。

### 33 质量基线
- id: quality-baseline
- title: 工程纪律与质量基线
- content:
  后端：make all = format-all + lint + typecheck + test；607 个 pytest 文件；CI 覆盖 Linux 与 Windows。
  前端：tsc -b 类型检查 + vitest（298 个测试文件）。
  国际化：zh / en 键对齐测试；错误码 197 个，前后端口径一致。
  跨平台约定：POSIX-only 行为显式守卫；测试不假设单一平台。
- sources: PRD §7；AGENTS.md §6–7。

### 34 章节页 · 五
- kind: section
- id: sec-delivery
- title: 五、部署、交付与二次开发
- content: 一条命令跑起来；需要时，也能深度定制与集成。

### 35 安装、升级与备份
- id: install-upgrade-backup
- title: 三种安装途径，平滑升级
- content:
  安装：一键脚本（install.sh / install.ps1 / install.bat，经 uv 建隔离环境）；PyPI（pip install ydsz-worker）；Docker Compose。
  初始化：ydsz-worker init 交互式向导，建库、JWT 密钥与首个管理员。
  运行：ydsz-worker run（可指定 host/port）；可注册系统服务（systemd / launchd / Windows 服务）。
  升级：ydsz-worker update 检查/下载/替换 wheel，保留数据目录并自动迁移。
  备份：ydsz-worker backup 导出/恢复（配置、工作区、技能包、插件、知识库、会话）。
- sources: README_CN.md「快速开始」；PRD DEP-01~05。

### 36 容器与编排部署
- id: deploy-containers
- title: 从单机到集群的部署包
- content:
  docker/：Dockerfile 与 Compose（默认 / 国内镜像 / Postgres / 移动 / 集群）。
  deploy/：统一收敛的部署目录——Docker Compose 变体与 Helm chart（release 名 ydsz，含 pgvector、多副本与 Ingress）。
  环境变量：YDSZ_PORT（默认 8088）、YDSZ_DEFAULT_PASSWORD、YDSZ_ADMIN_USERNAME、YDSZ_DATA 等。
  桌面客户端：从 Releases 获取 Windows / macOS / Linux 安装包。
- sources: PRD DEP-07；deploy/README_CN.md、docker/README_CN.md。

### 37 模型与语音
- id: models-voice
- title: 模型供给与多模态能力
- content:
  LLM 供应商：OpenAI 兼容 API、DashScope（千问）、Ollama 等预设；按 Agent 配置。
  模型管理：provider CRUD、测试、草稿测试、模型拉取；failover 与配额；Codex OAuth。
  语音：STT / TTS 配置与实时流（WS），presets / active 管理。
  媒体生成：火山 Ark 图像/视频设置与测试。
  本地 Embedding：ONNX 目录、状态、配置、下载与激活；可选依赖 pip install "ydsz-worker[local-embedding]"。
- sources: PRD OPS-01~04；README_CN.md。

### 38 CLI 与 API
- id: cli-api
- title: 24 个命令族与完整开放接口
- content:
  CLI 命令族（24 个）：init / run / service / config / user / agent / chats / channel / cron / provider / models / skills / admin / captcha / memory / backup / bridge / acp / plugin / update / clean / completion / version / cls。
  传输层次：离线（本地库）、Attach（运行中 HTTP/WS）、Embedded（进程内启动）；全局 --json 输出。
  HTTP API：REST + SSE/WebSocket 全覆盖；统一错误信封 {error:{code,message,details}}，消息按 Accept-Language 本地化（zh/en）。
  交互文档：/api/docs（Scalar，默认关闭，config.json 开启）。
- sources: PRD CLI-01~04、API-01~03；README_CN.md「CLI 参考」。

### 39 章节页 · 六
- kind: section
- id: sec-roadmap
- title: 六、路线图与生态合作
- content: 产品的下一步，也是生态伙伴的共同舞台。

### 40 版本历程
- id: release-history
- title: 四个版本批次，一条清晰主线
- content:
  v0.1.261020（2026-10-20）——品牌焕新：产品名、CLI、环境变量、安装路径与协议统一。
  v0.2.261222（2026-12-22）——通道与防护：同步网关 1.0.8（原生审批卡片、Slack/WhatsApp），共享资产防护与供应商删除保护。
  v0.3.261223（2026-12-23）——账号安全与工作区版本控制：MFA/Passkey、用户组授权、会话共享、Git 与检查点、主题包、用量分析、ACP Host、连接器扩容至 52。
  v0.4.261223（2026-12-23）——电脑操控、Tailscale 组网、远程备份、桌面端流 API 与 deploy/ 部署包；连接器 53。
- sources: CHANGELOG.md。

### 41 路线图
- id: roadmap
- title: 接下来做什么
- content:
  已完成：资源共享池、专家共享、PC 客户端、12 类 IM 通道、账号安全与工作区版本控制、电脑操控/Tailscale/远程备份、deploy/ 部署包。
  进行中：AgentTeams（Beta）；知识图谱闭环（HTTP 端点待补齐）；移动端客户端（内测中，当前形态为 PWA）。
  规划中：自进化能力（对话沉淀为技能）；企业知识大脑；Plugin Marketplace；对话式控制面；云边端一体。
  边界说明：原生移动端 App、知识图谱完整闭环尚未交付，本页不把它们表述为已实现能力。
- sources: README_CN.md「规划」；PRD §3.19、§6。

### 42 生态合作与行动建议
- kind: closing
- id: ecosystem-action
- title: 一起把企业 AI 助手做实
- content:
  合作方式：渠道代理与联合销售；解决方案集成（把工作台嵌入你的产品）；连接器 / 插件共建（53+ 连接器目录持续扩充）；专家与技能上架统一市场；开源贡献（MIT）。
  建议的 POC 路径：① ydsz-worker init 初始化 → ② ydsz-worker run 启动控制台 → ③ 接入一个 IM 通道 → ④ 用专家库创建一个专家 → ⑤ 挂载知识库验证问答 → ⑥ 评估 ACP / API 二次开发。
  获取与文档：安装脚本 https://install.ydsz.ai/install.sh ；Release 与源码 https://gitee.com/njydsz/ydsz-worker/releases/latest 。
- sources: README_CN.md「参与贡献」「相关项目」；scripts/README.md。

---

## 待补与风险清单（内部）

- 无外部市场数据：全稿不含第三方市场规模/排名数字，若后续需要，再单独核验补充。
- 知识图谱、移动端 App 属未闭环能力，已在 19、41 页明确标注状态。
- 联系方式仅使用仓库文档中已有的公开链接；如用户提供商务联系方式，可在 42 页替换。
