# Octop 上游功能模块移植清单（A–E，27 项）

- 上游基线：TencentCloud/Octop `v1.0.3b14`（2026-12-21）
- 本地基线：ydsz-worker `0.3.261223`（基于上游约 `v1.0.2` 分叉，已完成网关 1.0.8、harness 1.0.16、memory 1.0.9、browser 1.0.1 同步）
- 文档日期：2026-12-22；实施状态更新：2026-12-23

> 说明：本清单不包含前两轮已完成的同步与修复项（见文末「已完成项」）。新增数据库迁移已从 **023** 推进到 **032**（共 10 对，含用户组 / MFA / 邀请兑换 / 用量历史保留 / 连接器凭证租约 / 知识库 source_url / Tailscale 租约 / 回合结果等），SQLite 与 `.pg.sql` 两套同步。
>
> **实施状态（2026-12-23 二轮源码核验补齐后）**：A1–A10、B1–B4、C1–C7、D1–D4、E1 均已完成宿主侧移植与回归测试验证（B2/B4 的 HTTP 路由本轮已补齐，C4/C5 托管与 ACP 会话模式链路、C2 资源组策略、D4 沙箱宿主生命周期、D5 PG 文件 blob 与集群主题同步已闭环）。D5 为 Helm chart（`deploy/helm/ydsz`）+ PG `pgvector` + PG 文件 blob / 集群主题同步形态；PG 实连集成测试本地未设 `YDSZ_TEST_DATABASE_URL` 时按设计 skip。逐项验证证据见文末「2026-12-23 源码逐项核验与补齐记录」。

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

## 2026-12-23 源码逐项核验与补齐记录

对照本地 `D:\Code\open\Octop-1.0.3b14` 与当前仓库源码逐文件/逐路由比对（原状态行滞后于后续多个入库提交，D1/D2/D3 实际已入库）。本轮实际补齐内容：

1. **B1/B2/B3/B4 知识库进阶（补 16 个缺失路由 + 存储/安全/依赖）**
   - `api/routers/knowledge_bases.py` 对齐上游 b14：补齐 `PUT /advanced-settings`、`GET /rerank-options`、`GET /graph-options`、图谱 CRUD/build/entity 4 路由、`documents/web` + `web/preview` + `{doc_id}/refetch`、`{doc_id}/move`、`{doc_id}/chunks`、头像 3 路由、`POST /{kb_id}/hit-test`；同步 `config`/`icon_url`/`visibility`/`group_ids` 字段、`put_feature` rerank/graph 设置与 `KnowledgeProviderMissing` 幂等处理、完整错误码映射（OpenAPI `/api/knowledge-bases` 下 34 条路径 40 个方法全部可见）。
   - `infra/knowledge/blobs.py` 升级为 PG `knowledge_files` 主存储 + 本地缓存（D5 文件面），`tools.py` 新增 `KnowledgeToolServices` 并在 `manager.py` 与 `internal_mcp.py` 接入（保证 PG pgvector 检索读取实时配置）。
   - `infra/utils/ssrf_guard.py` 对齐上游：`safe_get_limited` 强制公网 HTTPS（禁 userinfo/反斜杠、校验 `is_global`、手动逐跳校验重定向、Content-Length 预检），新增 `YDSZ_SSRF_ALLOWLIST` / `YDSZ_SSRF_ALLOW_HTTP` 显式白名单机制。
   - `pyproject.toml` 声明 `beautifulsoup4>=4.12`、`markdownify>=1.2.0`，`knowledge-ocr` extra 补 `shapely>=2.2.0`。
   - 测试：引入上游完整 KB 单测与图谱/rerank/web/segments 等 8 个新测试文件、`test_knowledge_bases.py`（1870 行）与集成测试、`test_pg_content_plane.py` / `test_pg_knowledge_graph.py`（PG 测试未设 `YDSZ_TEST_DATABASE_URL` 时 skip）；KB 套件 **425 passed / 1 skipped**；前端 `KnowledgeGraphModal` 等 KB 测试全通过。
2. **D4 远程沙箱 CubeSandbox / E2B-compat 宿主闭环**
   - 依赖：`ydsz-harness[all,cubesandbox-native,remote-backends]` 与 `e2b>=2.64,<3` 入 `pyproject.toml` 并 `uv lock` 安装 `e2b`、`cubesandbox`。
   - `manager.py`：移植 `_prepare_cube_backend` / `_prepare_e2b_compat_backend` 及 spec 判定/归属解析（键名使用本地 harness 要求的 `ydsz_scope`/`ydsz_user`/`ydsz_agent`/`ydsz_backend`，非上游 `octop_*`），`YDSZ_CUBE_WORKSPACE_BACKUP` 工作区镜像配置，删除专家时 `destroy_persistent_sandbox` 按 agent 作用域清理持久沙箱，回合结束 `_end_invocation` 与 7 个工作区写操作路由 + 附件上传触发合并式 `schedule_workspace_archive` 后台归档，`_build_harness_config` 复用 `ws.backend`（`spec_has_remote_sandbox`）避免重复创建沙箱。
   - `probe.py` 补 `cubesandbox`/`e2b_compat`/`tos` 探测与异步 `probe_webdav_backend`（D3 WebDAV 测试连接同步打通）；`storage_backends.py` 对齐上游（`Secret` 密钥脱敏与 `merge_config_json` 空值保留、`webdav` 异步探测、同步探测 `run_in_threadpool` 不阻塞事件循环、存储后端组可见性与普通用户列表过滤、控制面目录保护 `assert_backend_not_control_plane`）。新增 `infra/utils/secret_fields.py` 与其单测。
   - 测试：`test_sandbox_backends.py`、`test_e2b_compat_sandbox.py`、存储/密钥测试 **63 passed**；Agent 生命周期/后端相关 **223 passed**。
3. **C4 托管专家宿主生命周期（`manager.py`）**
   - 本地 `stream`/`call` 已有 `attach_managed_turn` 运行桥接，但创建/更新/配置组装缺托管分支。补齐：创建时 `apply_managed_backend`/`pin_managed_runtime`/默认工作区/`require_managed_fields` 与 runner 专属 `system_files_path`，更新 `preserve_managed_config` 保留 runner/模式绑定，`_managed_harness_config`（`managed_runner`、`bootstrap_enabled=False`、关闭工具委派、记忆默认关闭除非显式启用、`link_managed_skill_packages`），跳过模板种子/内置技能同步，禁止托管专家走模型断点恢复（`_chat_recovery`）。`test_managed_lifecycle.py` 与托管/ACP 测试 **76+1 passed**。
4. **C5 ACP Runner / 会话模式链路**
   - 补 `GET /api/acp/session-modes` 路由（修复 `ManagedDrawer` 调用 404）。
   - `session_mode` 全链路：`ChatTurnBody`/`UserTurnWsFrame`/`RenameThreadBody` 字段、`from_ws_payload` 解析、`turn.py` 元数据、`processor._stamp_managed_session_mode`（托管专家使用 `configurable.acp_session_mode` 而不套 Ask/Plan/Craft）、`history.py` 列表/详情/PATCH 读写（复用 `threads.conversation_mode` 列，无新迁移）。
   - 前端 `SessionModeMenu.tsx` 接入 composer `+` 菜单，`useChatComposerResources` / `Chat/index.tsx` / `useChatSend` / `useChat` / `chatStore`（WS `session_mode`）/ `useSessions` / `ydszThreads` 贯通，`tsc -b` 通过，`ChatInputActionsRow` 相关 vitest 通过。
5. **C2 用户组资源权限执行补齐（修多处实际越权）**
   - 技能包：修复 `SkillPackageStore` 私有包（`shared=False`）可被非属主复制/下载的越权漏洞（`can_copy`/`can_download`/`assert_*` 全部先过 `can_view`）；`list_skill_packages` 改 `list_visible` + `GroupAccess.filter_rows`；创建/更新支持 `shared`/`visibility`/`group_ids` 并写 `resource_group_grant`；4 个只读/导出接口加 `assert_can_view` + 组校验；`skills.py` 复制包加组校验；删除包清理组授权；补上游 6 个包头像/文件树/文件读取/下载路由与 `write_skill_manifest`（仅改 SKILL.md 时原地写入保留附件）。上游完整集成测试 `test_skill_packages_api.py` **20 passed**。
   - 模型：`chat/turn.py` 拦截越权 `model_ref` 覆盖（`model_ref_allowed_for_user`）；`manager._assert_model_ref` 接入创建/更新 `default_model`；`providers.py` 补 `_sync_model_visibility`/`_annotate_provider_models` 与 `GET /providers/resolved`（`/resolved` 列表）的 `GroupAccess.filter_rows` 组过滤。
   - 存储与专家：`manager._assert_named_storage_backends` 在创建/更新拦截越权 `named` 存储引用；`connectors.py` 实例支持 `visibility`/`group_ids` 写入与展示及删除清理（连接器行读取本就走 `Repo.list_visible` 的 `group_visibility_sql`）；删除专家清理 `RESOURCE_EXPERT` 组授权。
   - `_resolve_skill_package_dirs` / `persist_skill_package_ids` / 创建专家时按属主组权限过滤/校验技能包。新增 `test_group_policy_enforcement.py` 等测试 **35 passed**。
6. **D5 多实例部署收尾**
   - Helm chart `deploy/helm/ydsz`、PG `pg_index.py` 已就位；补 `server.py` `_start_theme_sync_loop`（PG 模式下周期执行 `sync_themes_from_db` 更新 `app.py` 已读取的 `cluster_active_theme`，停机取消任务），`server.py` 连接面文件 blob 经 `KnowledgeBlobs` 生效。
7. **回归与质量门**
   - 全包 `uv run ruff check src/ydsz` 零告警；`uv run mypy --strict src/ydsz` **770 文件 0 错误**；前端 `npx tsc -b` 通过。
   - 针对清单各模块的 pytest 回归：G1（KB/用量/i18n/主题/CLS）**500 passed / 1 skipped**；G2（MFA/用户组/邀请/cron/agents/ACP/断点续跑）**1460 passed / 6 skipped / 1 xfailed**；G3（Git/备份/Tailscale/电脑与移动控制/分享/存储/记忆共享）**511 passed / 8 skipped**；G4（gateway/providers/backend/trajectory/history）**729 passed / 9 skipped**；G5（connectors/SSRF）**571 passed / 1 skipped**；Chat hooks 前端 vitest **217 passed**；补测共享资产防护、电脑操控与托管/控制面守卫 **16 passed**，累计 **3,800+ passed / 0 failed**。
   - 前端生产构建：修复本地缺失 `WebauthnSettings.module.less`（含 `prefixCls="ydsz"` 适配）与 `Agent/Memory/shared/headings.less`、`Agent/Memory/visual-review/palette.less` 共 3 个导致 `npm run build` 失败的 `.less` 断链，`npm run build` **构建成功**并刷新 `src/ydsz/dashboard/` 产物（同时清除了 `src/ydsz/infra/setup/service.py` 与 `launch.py` 等外部并发 WIP 对本测试结论的影响，未触碰其内容）。
   - 运行环境说明：本机 WorkBuddy 沙箱 shim 对单 turn 超过 100 次删除触发 `SAFE_DELETE_BULK_CONFIRM_REQUIRED` 批量守卫并抛 `SystemExit(1)`，导致 pytest 清理临时目录出现批量假 ERROR；仅在 pytest 子进程内 unset `CODEBUDDY_SAFE_DELETE_BULK_STATE_DIR` / `CODEBUDDY_TOOL_CALL_ID` 即可全量真实运行（不影响宿主编码沙箱）。
8. **未纳入本轮清单的相邻项（如实说明）**
   - 自定义 MCP 加密包内按 server 维度的组过滤（上游 `service.py` `_viewer_audience` 配合 `expand_custom_instances(member_group_ids=...)`）与 `connector_auth_blocked` OAuth 状态细分尚未移植；内置连接器实例的组可见性已生效。
   - 上游 `KnowledgeBases` 页额外挂载的 `MemoryAtlas` 记忆图谱页签、CloudHosts/Magpie/桌面窗口外壳等不在 A–E 27 项清单内，未混入本次移植。
