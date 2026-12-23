# Octop 上游功能模块移植清单（A–E，27 项）

- 上游基线：TencentCloud/Octop `v1.0.3b14`（2026-12-21）
- 本地基线：ydsz-worker `0.3.261223`（基于上游约 `v1.0.2` 分叉，已完成网关 1.0.8、harness 1.0.16、memory 1.0.9、browser 1.0.1 同步）
- 文档日期：2026-12-22；实施状态更新：2026-12-23

> 说明：本清单不包含前两轮已完成的同步与修复项（见文末「已完成项」）。新增数据库迁移已从 **023** 推进到 **032**（共 10 对，含用户组 / MFA / 邀请兑换 / 用量历史保留 / 连接器凭证租约 / 知识库 source_url / Tailscale 租约 / 回合结果等），SQLite 与 `.pg.sql` 两套同步。
>
> **实施状态（2026-12-23 更新）**：已交付 A2、A3、A4、A5、A6、A8、A9、A10、C1、C2、C3、C4、C6、C7、E1，以及 D1（电脑操控 / `infra/control/`）、D2（Tailscale 完整运行时）、D3（远程备份 / `infra/backup/remote/`）；知识库基础模块 A1/B1/B3 亦已入库。部分交付 B2、B4（infra 与前端画布就绪，HTTP 端点未接线）。D5（Helm 多实例）部分落地：chart 已更名 `ydsz` 并含 pgvector / 多副本 / Ingress。

## A. 建议优先移植（耦合度较低、收益直接）

| 编号 | 模块 | 上游范围 | 功能说明 | 依赖 / 风险 | 建议 |
|---|---|---|---|---|---|
| A1 | 知识库父子段索引与语义分块 | `infra/knowledge/segments.py`、`chunk.py` 重写，`index.py` / `retrieve.py` / `service.py` / `jobs.py` 适配；知识库预览前端 | 文档按标题/列表/步骤切分父段与子段，检索命中子段后带回父段上下文并展示分组 | 会改动现有 KB 分块与检索主链路；无新迁移、无新依赖；需回归现有知识库测试 | A1，优先 |
| A2 | 只读会话分享 | `api/routers/chat/share.py`、`db/repos/thread_shares.py`、`025` 中的 `thread_shares` 表；前端 `Share` 页面与分享弹窗 | 生成只读分享链接，支持撤销；分享页只读展示会话 | 需确认 worker 前端路由/公开访问鉴权；改动中等 | A2 |
| A3 | 工作区 Git 面板与逐轮文件变更 | `api/routers/workspace_git.py`、`file_checkpoints.py`、`infra/git/`（5 文件 1072 行）、`middleware/file_changes.py`、`file_capture.py`；前端 Git 状态/变更面板/TurnFileChangeCard | 工作区 Git 状态与 diff、逐轮文件快照、回合内改过文件与增删行数、可回退 | 会改中间件链与历史轨迹；需兼容本地 workspace/线程结构 | A3 |
| A4 | 用量统计多视图 + Turn Result | usage API、`db/repos/usage.py`、`027`/`032` 迁移；前端用量视图 | 按轮/专家/团队/主动关怀等维度统计 token 与模型调用，保存每轮结果 | 依赖现有 usage/home 报表；改动中等 | A4 |
| A5 | 新连接器 | `infra/connectors/gateway/adapters/` 新增：`gitea.py`、`cnb.py`、`eastmoney_mxds.py`、`ragflow.py`、`wps_knowledgebase.py`；前端 connector 图标/配置 | Gitea、CNB、东方财富妙想、RAGFlow、WPS 知识库接入 | 每个连接器较独立，可按单连接器逐个上线；RAGFlow/WPS 需额外配置校验 | A5，可拆分 |
| A6 | 可插拔前端主题 + 插件侧栏应用 | `api/routers/themes.py`、`infra/themes.py`、`theme_sync.py`；插件清单扩展、前端 `PluginAppPage`、Admin 插件主题面板 | 管理员安装/切换整套前端主题，多实例同步；插件声明侧栏页面按权限展示 | 需改前端构建/静态资源加载与插件宿主；两项可拆开做 | A6 |
| A7 | 会话失败 / 停止 / 迭代上限状态透出 | 会话列表与历史投影、`api/routers/chat/*`、usage/轨迹写入适配 | 列表与历史显示执行失败、停止、迭代上限；异常轮次写入用量账本和已启用的轨迹 | 与 A4 共用 usage/轨迹数据；无新依赖 | 随 A4 |
| A8 | 原生断点恢复（checkpoint 续跑） | chat API、agents manager、手动续跑校验与入口；harness 1.0.16 续跑接口 | 模型中断后从最新 checkpoint 继续，复用原取消机制与文件变更窗口，过滤时间戳造成的重复工具结果 | **harness 侧已就绪**（本轮同步）；需宿主 UI 入口与回归 | **优先** |
| A9 | 专家「每轮自动续跑次数」设置 | agent 高级设置、agent 配置 API/前端 | 每轮中断后自动续跑次数可配，默认 0 | 与 A8 同区域；小改动 | 随 A8 |
| A10 | 定时任务增强：知识库、团队视图、脚本 | cron manager/API、任务页前端 | 定时任务可使用知识库，任务页支持按团队查看与管理，任务可执行脚本 | 与现有 cron（011/002 迁移）共用数据；前端改动中等 | A10 |

## B. 知识库进阶能力（建议在 A1 之后做，避免重复改检索主链路）

| 编号 | 模块 | 上游范围 | 功能说明 | 依赖 / 风险 | 建议 |
|---|---|---|---|---|---|
| B1 | 按库配置预设 + PDF 按页 OCR 回退 | `infra/knowledge/params.py`、`parse.py`、`ocr.py`、`blobs.py`、`provider_missing.py`、KB API/前端设置页 | 每个知识库独立配置 chunk/检索/OCR 预设，扫描版/乱码 PDF 按页回退 OCR，知识库文件 blob 化 | 依赖 A1 的索引结构；上游 `knowledge_bases.py` 改动约 1100 行；`knowledge-ocr` 额外需要 `shapely` | B1 |
| B2 | 混合检索 + Rerank | `infra/knowledge/rerank.py`、`index.py` 关键词/混合检索、`params.py`；KB 设置页与供应商配置 | vector / keyword / hybrid 检索融合，重排模型配置与分数阈值 | 需扩展模型供应商对 rerank 的使用；中等复杂度 | B2 |
| B3 | 知识库网页导入 | `infra/knowledge/web.py`、`030_knowledge_document_source_url`、KB API/前端导入入口；`beautifulsoup4`、`markdownify` | 输入 URL 抓取网页保存为 Markdown 快照并刷新 | 依赖 A1/B1 的文档与 blob 结构；需处理 SSRF/网页解析 | B3 |
| B4 | 知识图谱 | `graph.py`、`graph_extract.py`、`graph_store.py`（约 1376 行）、KG 抽取任务、`knowledge` 路由与前端 `KnowledgeGraphCanvas/Modal` | 从文档片段抽取实体关系，构建图谱，检索时沿图谱补充片段 | 依赖对话模型、A1/B1；SQLite sidecar + PG 表；前端工作量较大 | B4（较重） |

## C. 认证、权限与专家能力

| 编号 | 模块 | 上游范围 | 功能说明 | 依赖 / 风险 | 建议 |
|---|---|---|---|---|---|
| C1 | MFA / Passkey | `infra/auth/mfa/`（7 文件 1382 行）、`api/routers/auth_mfa.py`、`auth_device.py`、`025` 中的 MFA 表；前端登录/账户安全页 | TOTP 二次验证、无密码 Passkey、恢复码、设备会话管理 | 新增依赖 `pyotp>=2.10.0`、`webauthn>=3.0.1`；改登录主链路，安全敏感，需完整回归登录/SSO/LDAP | C1（高优先但需细心） |
| C2 | 用户组与资源共享 | `023_user_groups`、`024_user_group_profile`、`user_groups` 路由与仓库、各资源授权检查；前端 Admin 用户组与权限选择器 | 用户组，按组限制专家/技能包/知识库/连接器/模型/存储可见性，资源共享 | 横切几乎所有资源路由，需与本地现有 `user_policy`/权限模型合并；改动面最大 | C2（需专项设计） |
| C3 | 邀请增强 | `026_invite_redemptions`、`029_invite_expert_template`、邀请 API/前端 | 邀请码可多次使用/限额、兑换记录、邀请时创建默认专家与模板 | 可在用户组/MFA 之后做，相对独立 | C3 |
| C4 | 托管专家 | `infra/agents/managed.py`、`managed_seed/`、`api/routers/managed.py`；前端托管专家入口 | 专家交给外部后端 Agent（如 OpenCode）托管运行，支持会话模式与插件/知识库/回调 | 依赖运行器与 ACP/后端协议，改动专家生命周期与路由 | C4 |
| C5 | ACP Runner 体系 | `infra/agents/acp/`（14 文件）、相关 API/前端 `Agent/ACP` 页面 | 内置 ACP Runner：DeepSeek Harness、Qwen Code、Antigravity，会话/权限/MCP/记忆桥接 | harness 已具备部分 ACP 代码，宿主侧需整体补齐；依赖 `agent-client-protocol`、可选 `psutil` | C5 |
| C6 | 共享记忆服务终端接入 | `api/routers/memory*.py`、终端凭据下发与安装引导；memory 1.0.9 `[server]` 已就绪 | Claude Code / Codex / Cursor / Kiro / DSH 一键接入共享记忆服务；Codex 支持 ChatGPT 账号登录并同步可用模型 | 组件能力已同步；需宿主凭据轮换/撤销与设置页 | C6 |
| C7 | 专家代表用户调用本机 API | `api/routers/workspace*.py`/新路由、工具审批适配 | 专家可代表已确认的对话用户调用本机 API，写入类操作必须经过工具审批 | 安全敏感，需身份传递、审计与审批链路改造 | C7（需专项设计） |

## D. 重投入模块（需单独排期）

| 编号 | 模块 | 上游范围 | 功能说明 | 依赖 / 风险 | 建议 |
|---|---|---|---|---|---|
| D1 | 电脑操控 / 远程桌面 / 移动端控制 | `api/routers/computer_use.py`、`infra/agents/computer_use.py`、`control/computer_use*`、`control/desktop/`（12 文件约 1 万行）、`control/mobile/`（12 文件约 2.9 千行）、`control/browser/`、内置 `open-computer-use` skill；前端 ComputerUseCard/DesktopTargetModal | 专家操作本机/远程桌面、移动端，接管时显示边框/横幅/停止按钮，活动审计 | 体量很大，涉及桌面/移动端依赖与远程连接协议；建议拆成「本机电脑操控」「远程桌面」「移动端」三期 | D1 |
| D2 | Tailscale 内置插件 | `infra/agents/plugins/bundled/tailscale/`、`infra/tailscale/`（9 文件 1327 行）、`api/routers/tailscale.py`、`031_tailscale_runtime_lease`、插件管理页 UI | 管理员登录一次后实例加入 tailnet，专家访问内网机器，租约管理 | 需下载/托管 tailscale 二进制与网络权限，运维属性强 | D2 |
| D3 | 远程备份目标 | `infra/backup/remote/`（11 文件 1728 行）、备份 API/设置页；`boto3` 已有、WebDAV/其他 SDK 按需 | 工作区/数据备份到 COS、S3、WebDAV 等远程目标 | 涉及凭据加密、定时备份、恢复链路；可按目标分步接 | D3 |
| D4 | 远程沙箱存储后端（CubeSandbox / E2B-compat） | 宿主 `infra/backend/` 适配、后端配置/UI/探测；harness 侧 `cube_sandbox.py` / `e2b_compat_sandbox.py` 已随 1.0.16 同步 | 专家使用云端 CubeSandbox 或 E2B 兼容远程沙箱，用完销毁或持久复用 | 根依赖需补 `e2b>=2.64,<3`、`cubesandbox>=0.8,<0.9` 等可选组，涉及凭证/租约/回收 | D4 |
| D5 | 多实例部署（PG 控制面 + Helm） | `deploy/`、Helm chart、PG 版技能包/知识库存储 `pg_index.py`、控制面服务改造 | 多实例共用 PostgreSQL，支持 Helm 集群部署 | 部署/架构级改造，需环境配套，不建议和功能移植混做 | D5 |

## E. 可观测性

| 编号 | 模块 | 上游范围 | 功能说明 | 依赖 / 风险 | 建议 |
|---|---|---|---|---|---|
| E1 | CLS / AgentObs 可观测接入 | `infra/observability/` 适配、部署与环境变量、设置页 | 将 trace / metric 上报腾讯云 CLS，与现有 langfuse 路线并存 | 需 CLS 凭据、日志主题与索引；不阻塞其它模块 | E1 |

## 附：本轮对话 A–E 功能点对照复核（2026-12-22）

| 前次编号 | 功能点 | 对应本文档 | 结论 |
|---|---|---|---|
| 前 A1 | 会话失败/停止/迭代上限 + 异常轮次入账本与轨迹 | **A7** | 新增 |
| 前 A2 | 原生断点恢复 | **A8** | 新增（组件已就绪） |
| 前 A3 | 每轮自动续跑次数 | **A9** | 新增 |
| 前 B1 | 知识库父子段索引 | A1 | 已覆盖 |
| 前 B2 | 按库配置 / 检索护栏 / 命中测试 / 关键词+混合检索 | B1 + B2 | 已覆盖 |
| 前 B3 | PDF 按页 OCR 回退 | B1 | 已覆盖 |
| 前 B4 | 公开网页导入刷新 | B3 | 已覆盖 |
| 前 B5 | RAGFlow / WeKnora 连接器 | A5 | 已覆盖（A5 另含 Gitea/CNB/东方财富/WPS） |
| 前 C1 | 电脑操控 / 远程桌面 | D1 | 已覆盖 |
| 前 C2 | Tailscale 内置插件 | D2 | 已覆盖 |
| 前 D1 | IM 追问/审批原生卡片接线 | 文末「已完成项」 | 部分：gateway 能力已同步，宿主 `hitl/coordinator.py`、`process/processor.py` 已有接线；建议补会话级回归后再视为完成 |
| 前 E1 | 邀请用户可选专家模板 | C3 | 已覆盖 |
| 前 E2 | CLS / AgentObs 可观测 | **E1** | 新增 |
| 前 E3 | Antigravity / DeepSeek Harness Runner | C5 | 已覆盖 |
| 前 E4 | 插件侧栏应用 + 主题管理 | A6 | 已覆盖 |

## 建议实施顺序

`A1 → A8 → A9 → A7 → A2 → A3 → A4 → A5 → A6 → A10 → B1 → B2 → B3 → B4 → C1 → C2 → C3 → C4 → C5 → C6 → C7 → D1…D5 → E1`

（A8/A9 提前：harness 1.0.16 已提供续跑能力，宿主只差接线与回归；A7 依赖 A4 的账本口径。）

其中：
- A 组均为中等规模、相对独立的增强，适合连续落地。
- B 组依赖 A1 的知识库索引升级，建议 A1 验收后再推进。
- C1/C2 改动登录与全局权限，需单独立项评估；C7 同理。
- D 组体量大或依赖外部运行环境，建议单独排期并拆分交付。

## 本次完整性复核新增（原清单未覆盖）

- **A7/A8/A9**：会话失败状态透出、原生断点恢复、每轮自动续跑次数（上游 b14 核心能力，harness 1.0.16 组件侧已就绪）。
- **A10**：定时任务可用知识库、团队任务视图、任务脚本（上游 b11/b9）。
- **C6**：共享记忆服务终端接入与 Codex 账号登录（上游 b7/b11；memory 1.0.9 `[server]` 已同步）。
- **C7**：专家代表用户调用本机 API（上游 b9，安全敏感）。
- **E1**：CLS / AgentObs 可观测接入（上游 b11/b8）。

## 已完成、不再列入的项

- 网关 1.0.8 同步与宿主原生审批/提问卡片；Slack/WhatsApp 通道；渠道健康指标卡片。
- 共享专家资产防护、供应商删除引用检查、Docker 卷剥离、截图路径隔离、浏览器画面坐标映射。
- 知识库 XLSX 解析、远端嵌入校验、同文档索引串行；PG 连接代理 `executemany`、SQLite 安全关闭；未答完提问按线程隔离。
- 四组件同步至 harness 1.0.16 / gateway 1.0.8 / memory 1.0.9 / browser 1.0.1；其中 harness 侧的 checkpoint 续跑（A8）、e2b_compat / CubeSandbox（D4）、飞书 CardKit 与钉钉流式卡片等组件能力已可用，宿主接线另计。
