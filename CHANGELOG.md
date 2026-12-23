# Changelog

本文件记录项目的所有重要变更。

格式遵循 [Keep a Changelog](https://keepachangelog.com/en/1.1.0/)；版本号采用 `X.Y.YYMMDD`（发布批次 + 构建日期），与镜像 tag / Git tag 保持一致。

## [0.5.261223] - 2026-12-23

### 新增
- **聊天会话模式**：会话模式菜单（`SessionModeMenu`）与 ACP 会话模式路由，支持在会话内切换模式并同步到 ACP 宿主。
- **Windows 服务**：`ydsz-worker service start|stop|restart|status` 支持 Windows SCM（`sc.exe` 驱动 + `infra/setup/win_service.py` 服务宿主，不依赖 pywin32），`launch.run_foreground` 新增 `shutdown_event` 停机信号。
- **电脑操控守卫**：活动检测、总开关与共享资产防护（测试补齐）。
- **`infra/utils/secret_fields.py`**：密钥字段识别与脱敏工具；PostgreSQL 知识图谱与沙箱后端加固。
- **记忆可视化回顾**：记忆页 visual review 配色与标题样式；Webauthn 设置页样式刷新。
- **产品商业介绍**：`云顶数字工作台产品商业介绍/`（叙事、设计规范与 42 页 deck）。

### 变更
- 容器资产收敛：移除旧 `docker/` 目录，统一到 `deploy/docker/`；数据卷固定 `/data/.ydsz-worker`、宿主机 `~/.ydsz-worker`，镜像与容器名统一 `ydsz-worker`（Compose / Helm / README / `.env.example` / tests 同步）。
- CLI 文档修正：`README` 中无效的 `ydsz-worker channel install` 替换为 `channel config` / `channel bind qq|wecom|weixin` / `channel feishu-setup`。
- Windows 服务宿主机状态机修正：区分「线程已启动 / 已退出」事件（原实现仅在服务结束时置位，会把正常运行误报为启动失败），崩溃时由唯一路径向 SCM 报告 `STOP_PENDING→STOPPED`，状态转换加锁去重。
- 首次启动引导：`ydsz-worker run` 不再被误解为可用 `YDSZ_ADMIN_PASSWORD` 自动建号；未初始化且设置了 `YDSZ_ADMIN_*` 时打印 `init --yes` 提示，`docs/configuration.md` / `user-guide.md` 同步口径。
- 文档同步：PRD 升版 v0.5.261223；`README` 徽章 / `release-version-matrix.md` / Helm `appVersion` / 官网 Changelog 随代码刷新。

## [0.4.261223] - 2026-12-23

### 新增
- **电脑操控（Computer Use）**：`/api/computer-use/{status,install,target,permissions/*}` 与 `GET/POST /api/agents/{id}/computer-use`；新增 `infra/control/`（computer use session、ocu 启动、browser/desktop/mobile 宿主控制）；内置技能 `open-computer-use`；控制台 ComputerUseCard 与 DesktopTargetModal。
- **Tailscale 组网**：`infra/tailscale/`（二进制下载、守护进程、OAuth 登录、租约）、`/api/tailscale/{status,connect,disconnect}` 与内置插件（管理员 opt-in）。
- **远程备份**：`infra/backup/remote/`（S3 / WebDAV provider、engine/guards/registry/resolve）、自动远程备份（`config.backup.remote_*`）、备份恢复页 RemoteBackupSection。
- **桌面端能力**：`/api/desktop/{install,uninstall,status,geometry}` 与 WebSocket `/desktop-stream/ws`。
- **部署目录 `deploy/`**：Dockerfile、Compose（默认 / 国内镜像 / Postgres / 移动 / 集群）与 Helm chart（更名 `ydsz`，pgvector + 多副本 + Ingress）。
- **内置技能 office-documents**（含 `scripts/render.py`）；**连接器**新增 `open-computer-use`（内置目录 52 → 53）。
- **存储管理 UI**：Admin Storage 卡片 / 抽屉与后端 kind 扩展。

### 变更
- 移动端：移除 `src/ydsz/infra/mobile` 宿主探针包，保留 `/api/mobile/*` API；能力由 `capabilities.mobile.enabled` 控制（默认关闭）。
- 备份子系统刷新（auto / manifest / pg_dump / snapshot / store / system_archive / workspace_archive）并补齐测试。
- 文档同步：PRD 升版 v0.4.261223；`api.md` / `configuration.md` / `user-guide.md` / 版本矩阵随代码刷新。

## [0.3.261223] - 2026-12-23

### 新增
- **MFA / WebAuthn 账号安全**：登录接入 MFA 挑战（TOTP / WebAuthn / 恢复码三因子），支持 Passkey 免密登录、`reauth` 短时令牌与管理员重置；新增账户安全抽屉与 Webauthn 设置页。
- **设备凭证**：设备注册换取访问令牌，支持吊销与设备列表（`api/routers/auth_device.py`）。
- **用户组与资源授权**：用户组/成员/群组头像，按专家、知识库、连接器、模型、存储、插件、Bridge、技能包八类资源的可见性授权（`user_group(_member)`、`resource_group_grant`）；统一 `user_may_access_agent` 访问闸门，HTTP 与记忆 MCP 共用。
- **邀请制增强**：邀请启用开关、次数上限、兑换记录与 IP 限流；邀请可预置默认专家与专家模板（`create_default_expert` / `expert_template_id`）。
- **会话共享**：只读公开分享链接（创建/轮换/撤销），transcript 脱敏（隐去账号标识与站内文件链接），新增 `/share/:shareId` 公开落地页。
- **工作区 Git 集成**：新增 `infra/git/`（状态/差异/日志/暂存/丢弃/提交，支持签名），聊天内提供 Git 审阅面板与单轮文件改动卡片。
- **文件检查点与回合续跑**：每轮文件检查点（汇总/最新/恢复），对话中断后可 `resume_turn` 续跑；轨迹账本补 turn 事件与回合耗时。
- **主题系统**：主题 ZIP 上传/预览/切换/删除，DB 持久化（`control_files`）与 PostgreSQL 集群间定时同步；活动主题加载失败返回 503 错误页。
- **插件前端 App**：插件可声明前端应用，侧栏入口与 `/apps/:pluginId/:appId` 沙箱页。
- **用量分析**：TokenUsage 升级为总览/趋势/日历/台账/会话/上下文健康分视图；后台 LLM 调用计入用量；重建 `usage_log`，删除 agent/用户后仍保留历史（新增 `agent_name`/`username`）。
- **记忆共享**：外部 MCP 客户端经一次性码换取管理会话，spaces/tokens 发放/轮换/吊销，Codex 模型配置与记忆评审。
- **受管 ACP 代理**：`kind=managed` 的 ACP runner 专家，固定根工作区与简化 runtime。
- **ACP Host**：探测/安装主机 ACP CLI（OpenCode / Claude Code / Codex 等）并发送探针提问。
- **统一文本助手**：表单字段生成/润色（`POST /api/text/assist`），自动选模。
- **App Config API**：`GET/PUT /api/admin/app-config` 与 `PUT /api/admin/app-config/raw` 读写 `config.json`（权限 `app_config`），主题立即生效、其余重启生效。
- **可观测新增腾讯云 CLS**：Langfuse / CLS 双后端配置、CLS 应用发现与 API Key 管理、连通性测试；新增 `ydsz-worker cls show|test|config|configure|create-api-key`。
- **存储后端扩展**：新增腾讯云 TOS、CubeSandbox、E2B 兼容种类与 WebDAV 图标。
- **连接器扩容**：自 Octop v1.0.3b14 移植 gitea、cnb、eastmoney-mxds、ragflow、wps-knowledgebase 五个适配器（内置目录 47 → 52 种），并支持浏览器登录授权流。
- **知识图谱基础设施**：实体/关系抽取、图存储（按库 sidecar / PG 表）、分段与重排模块就绪；前端画布已上线，HTTP 端点待补齐（不计入已交付）。

### 修复
- 轨迹投影修复 surrogate 对与思考块投影；知识库索引任务并发与指标统计更新。
- SSRF 防护与宿主目录加固；供应商引用校验（references provider）。
- 连接器内部 token 回填与日志脱敏；kdocs token 归一化。

### 变更
- DB schema 水位 22 → 32（迁移 023–032）：用户组/资料、MFA、邀请兑换、用量历史保留、连接器凭证租约、邀请专家模板、知识库 `source_url`、Tailscale 租约、回合结果。
- 新增依赖 `pyotp`、`webauthn`、`tencentcloud-sdk-python`；`skill_packages.shared`、`threads.last_turn_id/last_turn_json`、`usage_log.turn_id/outcome_json` 等表结构演进。
- 文档全量同步：PRD 升版至 v0.3.261223，`api.md` / `cli.md` / `configuration.md` / `user-guide.md` / `connectors.md` 等随代码刷新。

## [0.2.261222] - 2026-12-22

### 新增
- 同步 `ydsz-gateway` 1.0.8：飞书/钉钉/企业微信/QQ/Telegram 原生审批与提问卡片、流式卡片、图片 MIME 嗅探、群策略、Slack（Socket Mode / Events API）与 WhatsApp（Cloud API / WAHA / Evolution）通道。
- 接入网关原生审批与提问卡片：新增 `hitl/approval_prompt.py`，宿主侧网关支持 `request_approval` 发送、问题卡片顺序校验与回调元数据识别，审批支持 `tool` / `all` 会话级放行；聊天端补齐 Slack、WhatsApp 配置表单、图标与中英文文案。
- 共享专家资产防护：非所有者读取/下载/预览技能、提示词、配置或打包产物时被拒绝；新增 `SharedAgentAssetGuardMiddleware` 拦截工具导出、打包、发送与修改专家内部文件。
- 供应商删除保护覆盖专家默认模型、可用供应商、记忆辅助模型、全局对话模型、会话固定模型、知识库向量/OCR 模型，并返回逐项占用说明；删除时清理用户首选模型偏好。
- 新增浏览器截图路径约束（限制在专家工作区 `outbound/screenshots` 内）与 Docker 后端运行时卷剥离（忽略宿主机目录挂载）。

### 修复
- 浏览器画面点击坐标按 `object-fit`（contain / cover / scale-down / none）映射真实内容区域，留白区域点击落到边界内。
- 知识库索引：同一文档的并发索引任务串行执行；XLSX 忽略非法文档属性并避免稀疏表被格式化单元格撑到 16,384 列；远端嵌入响应按 `index` 还原顺序并校验维度/有限值。
- PostgreSQL 控制面连接代理补齐 `executemany`，SQLite 连接池关闭时等待进行中的查询；未答完的提问在原始块流入口同样按线程隔离。
- 渠道运行时状态透出 `health_metrics` 与 `channel_health()`，渠道卡片展示最近入站时间、重连/丢弃计数。

### 变更
- 根依赖补齐 `httpx[socks]>=0.27`、`python-socks>=2.4`，并同步 `aiohttp>=3.10`、`pillow>=13.0.0`、`boto3>=1.40.61,<1.40.62` 约束；`ydsz-harness`、`ydsz-gateway`、`ydsz-memory`、`ydsz-browser` 最低版本提升至 1.0.16 / 1.0.8 / 1.0.9 / 1.0.1，更新锁文件与版本矩阵。
- 补充审批卡片、提问卡片与供应商引用说明中英文文案。

## [0.1.261020] - 2026-10-20

### 变更
- 品牌焕新：统一产品视觉与定位
  - 产品副标题更新为「会思考，能干活，陪企业成长的智能伙伴」
  - 产品名统一为"云顶数字工作台 / Ydsz Worker"
  - CLI 命令统一为 `ydsz-worker`
  - 环境变量统一为 `YDSZ_*` 前缀
  - 包名统一为 `ydsz-worker`
  - 安装路径统一为 `~/.ydsz-worker/`
  - 本项目基于 MIT 协议开源
