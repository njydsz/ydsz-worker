# 视觉设计规范 · 云顶数字工作台产品商业介绍

## 一、全稿视觉规范

### 参考与覆盖项

- 方向：赤陶商务（阶段 1 选定，色源取自项目设计系统 `dashboard/src/styles/theme-vars.css` 品牌主色 Ember 暖红 `#E2472E` 及其 Receipt 色板）。
- 未采用成套预设模板；按本稿内容自建视觉系统。覆盖项：封面用品牌暖底而非纯白；强调色使用暖红，青绿只作数据/辅助点缀。
- 色彩预算：主色 1（暖红）+ 辅助 1（青绿）+ 中性（墨色/灰阶）共 3 组，不超过 4 色警告线。字体族 2 组：中文黑体族 + 等宽族（仅用于命令/代码式标签）。

### 画布与安全区

- 画布：1280 × 720（px）。
- 安全区（theme `spacing.safe`）：48；版心左右各 64、上 48、下 64；正文可用区 x∈[64,1216]，y∈[48,656]，宽 1152。页脚位于安全区外（装饰层，允许越界）。
- 间距尺度：8 / 12 / 16 / 24 / 32 / 48；卡片内边距 24–32；卡片间距 16–20。

### 共用页头与页脚

- 页头（正文页）：eyebrow（章节小标，暖红，20px，字重 500，位于 x=64,y=44）+ 标题（34px，700，y≈74）+ 标题下 1px 分隔线（自 x=64 起宽 1152，暖红 48px 短粗段 + 浅线延伸）。
- 页脚（除封面/结束页外所有页面复用同一几何）：父框为 Slide；绝对定位框 left=64、top=664、width=1152、height=32；flex 行，左「云顶数字工作台 · Ydsz Worker」（14px，灰），右「NN / 42」页码（14px，灰）；上方 1px 分隔线 y=656（x 64→1216）。
- 封面与结束页例外：不使用正文页脚；封面底部信息条位于安全区内。
- 来源行计入正文区，置于正文末尾、页脚之上（最小间距 16），不推低页脚。

### 字体与文字层级

| 角色 | 字体 | 字号/字重 | 行高 | 颜色 |
| --- | --- | --- | --- | --- |
| 封面主标 | 黑体族 | 56 / 700 | 1.15 | 墨色 |
| 章节页序号 | 黑体族 | 120 / 700 | 1.0 | 暖红 |
| 章节页标题 | 黑体族 | 44 / 700 | 1.2 | 墨色 |
| 正文页标题 | 黑体族 | 34 / 700 | 1.25 | 墨色 |
| eyebrow | 黑体族 | 20 / 500 | 1.2 | 暖红 |
| 正文 | 黑体族 | 24 / 400 | 1.6 | 墨色 |
| 卡片标题 | 黑体族 | 22–24 / 600 | 1.4 | 墨色 |
| 注释/来源 | 黑体族 | 16 / 400 | 1.5 | 次级灰 |
| 代码/命令标签 | 等宽族 | 18 / 400 | 1.4 | 暖红或墨色 |

- 字体族：`"Microsoft YaHei","PingFang SC","Noto Sans CJK SC","Source Han Sans SC",sans-serif`；等宽 `"Cascadia Mono",ui-monospace,Consolas,monospace`。
- 现场中文正文从 24 起步；脚注级 16 不作为正文默认。首批页面渲染检查项：目标机器上黑体族的实际回退字体，若缺失则降级为系统默认 sans 并复核换行。

### 色彩

| 语义 | 值 | 用途 |
| --- | --- | --- |
| 画布 canvas | `#FFFFFF` | 页面底色（正文页白底） |
| 暖纸 paper | `#FDF7F4` | 封面/章节页底色、柔和填充 |
| 墨色 ink | `#1F2430` | 标题与正文 |
| 次级灰 muted | `#5B6474` | 注释、来源、轴标签、细线 |
| 主色 ember | `#E2472E` | 强调、关键数据、eyebrow、短粗分隔段 |
| 辅助 teal | `#0F6E56` | 第二数据系列、成功/已交付标记 |

- 单页用色从以上六键中取 ≤4；细线与卡片边统一用 `$color.muted`，需要更弱时降低元素 `opacity`，不再新增色值。
- 主色上的文字使用 `$color.canvas`（白）。

- 分类映射一致：暖红 = 产品/主叙事；青绿 = 已交付能力与对照项；灰 = 结构与注释。
- 不使用渐变；只用实色平涂与 0.5–1px 细线。

### 常用元素

- 卡片：白底、1px `#E9E0DA` 边、圆角 12、内边距 24–28；标题 22–24/600，正文 20–24。
- 表格：表头浅主色块 `#FBE9E3` 或墨色反白（仅一张表用反白），行高充足，正文 20–22；数值列右对齐。
- 胶囊标签：圆角 999，底 `#FBE9E3`、字 `#C53A23`，18px。
- 结构图/流程图：可编辑 Box + Line（箭头），节点白底暖红边或墨色边，标注直接写在节点内。
- 时间线/版本历程：横向节点 + 年份锚点。
- 图像：本稿不采用照片或截图；不使用生成图片。所有图形由形状、线条、表格与文字构成。

### 素材清单

无需外部素材。全部页面使用形状、连线、表格与文字实现；`assets/` 保持为空。若后续需要产品界面证据，再单独从仓库截图核验后加入，不在本阶段预设。

---

## 二、逐页布局方案

> 通用骨架：页头（eyebrow+标题+分隔线）→ 正文区（y≈132–640）→ 共用页脚。下列 layout 只描述正文区安排。

### cover
- layout: 左侧 60% 放置主标两行+Slogan+辅助信息条；右侧竖向暖红色带（约 96px 宽）+ 两个错位浅暖色块构成几何构图；无页脚。
- components: Text、Box（装饰色块）。
- emphasis: 主标「云顶数字工作台」最大字号；暖红色带锚定画面重心。

### contents
- layout: 标题下方六行目录，每行：章序号（暖红大号）+ 章名 + 一句话说明，行间细分隔线；右侧留白放一个细竖色带。
- components: Text、Box。
- emphasis: 章节名称左对齐成列，视线自上而下。

### sec-proposition
- layout: 左侧超大章节序号「01」，右侧章节标题与导语；底部一条暖红长条。
- components: Text、Box。
- emphasis: 序号体量。

### enterprise-tensions
- layout: 三张等宽卡片横排（数据主权↔云端便利／只会回答↔需要干活／一次配置↔长期沉淀），每卡顶部胶囊标签 + 主体一句；底部一行小字注明「本页为产品定位观察，非第三方统计」。
- components: Box、Text。
- emphasis: 三卡等权，形成并列张力。

### positioning
- layout: 上部一句话定位（大字）；下部三列价值支点卡（会思考/能干活/陪企业成长），每列图标位（几何形）+ 一句解释；最底一行设计原则短句。
- components: Box、Text。
- emphasis: 三个支点等宽等权。

### users-scenarios
- layout: 上半为四行两列表格（用户｜典型场景）；下半一行六个场景胶囊。
- components: Table（或 Box+Text 网格）、Text。
- emphasis: 表格行距清晰，场景胶囊收束。

### upstream-opensource
- layout: 左侧一段关系说明 + 开源承诺；右侧四个上游组件版本卡（gateway/harness/memory/browser + 版本号）；底部 MIT 标签。
- components: Box、Text。
- emphasis: 版本号使用等宽字体，形成可信度。

### sec-overview
- layout: 同章节页骨架，序号「02」。
- components: Text、Box。
- emphasis: 序号体量。

### architecture
- layout: 主体为五层堆叠结构图（Surface/API/Domain/Reusable libs/Storage），每层右侧列出代表模块；右侧竖向「单进程」标注条；底部一行关键特征说明。
- components: Box、Line、Text。
- emphasis: 层级归属清晰；「单进程、重启重建」作为结论行。

### message-pipeline
- layout: 上部横向管线图（入口→InboundMessage→GlobalProcessor→ThreadRegistry→HarnessAgent→stream_project→归档/轨迹），下部三小块说明流式事件、会话线程、审批 HITL。
- components: Box、Line（箭头）、Text。
- emphasis: 主管线一眼贯通；异常路径（hitl_required）明确画出。

### glossary
- layout: 八行术语表，左列术语（暖红标签样式）+ 右列解释；两列对齐。
- components: Text、Box（标签底）。
- emphasis: 术语列成列，检索感。

### entry-matrix
- layout: 六个入口卡，三列两行等宽；每卡：入口名 + 一行说明。
- components: Box、Text。
- emphasis: 卡片网格整齐；Web 控制台作为默认项加暖红描边。

### sec-capabilities
- layout: 同章节页骨架，序号「03」。
- components: Text、Box。
- emphasis: 序号体量。

### multi-agent
- layout: 上部一行三个要点条（独立工作区与供应商／生命周期／访问闸门）；中部 MBTI 与专家库两个信息块；右侧或下部放生命周期步骤线（create→seed→start→reload→stop→delete）。
- components: Box、Text、Line。
- emphasis: 专家库数量「30+」与「16 型人格」做数字强调。

### agent-teams
- layout: 左侧机制说明（协调者/成员/inbox/turn），右侧简化泳道图：协调者 → 成员专家 → 回复落回父线程 → 推送控制台/IM；底部 Beta 胶囊。
- components: Box、Line、Text。
- emphasis: Beta 状态可见但不夸大。

### chat-experience
- layout: 左列流式与命令（WS/SSE、斜杠命令、@提及）；右列审批与续跑（HITL 策略 once/tool/all、断线恢复、resume_turn）；底部一行事件类型标签。
- components: Box、Text。
- emphasis: 双列对读，避免堆卡片。

### im-channels
- layout: 12 行通道表（通道｜凭证），表头反白；表下一行统一抽象与原生审批卡片说明。
- components: Table、Text。
- emphasis: 表格查阅性；12 类数量在标题/导语中点明。

### cron
- layout: 左侧触发类型四标签（interval/cron/date/agently）+ 右侧任务类型三标签（text/agent/script）；下方调度健壮性与管理的两条说明。
- components: Box、Text。
- emphasis: 标签用胶囊样式，两类触发区分色。

### knowledge-base
- layout: 四个等宽块（语料来源／切块嵌入／检索／知识图谱在建）；每块两行短句；知识图谱块用青绿「在建」胶囊。
- components: Box、Text。
- emphasis: 「在建」状态必须显式可见。

### memory
- layout: 三层记忆横条（长期/情景/语义）作主轴；下方四小块：管理面板、候选审核、瘦身、便携迁移；右侧一条记忆共享说明。
- components: Box、Text。
- emphasis: 三层记忆为主视觉。

### control-matrix
- layout: 五行表格（能力｜说明），首行浏览器 AI+；表下一行文件系统工具补充说明；电脑操控行加暖红强调（本版新增）。
- components: Table、Text。
- emphasis: 表格精确查阅；新版能力可标注「v0.4 新增」。

### acp
- layout: 左右对称两栏（入站 stdio ACP／出站 Runner），每栏三步说明；底部一行内置 Runner 标签（OpenCode/CodeBuddy/Claude Code/Codex）+ Host/受管代理补充。
- components: Box、Text。
- emphasis: 双向结构对仗。

### connectors
- layout: 七行分类表（分类｜数量｜代表）；表下一行接入方式（OAuth2/API Key/自定义 Header/浏览器登录流）与三种 MCP 模式说明。
- components: Table、Text。
- emphasis: 数量列右对齐；53 种在导语强调。

### plugins-market
- layout: 五个块（插件/技能与技能包/统一市场/SkillHub/主题包）横排或 2+3 排列；每块两行；插件块标注「内置示例 9 个」。
- components: Box、Text。
- emphasis: 生态层级清楚。

### bridge
- layout: 左侧连接管理四步（probe/create/connect/disconnect）；右侧安全边界三条（白名单/SSRF/owner 鉴权）；中间一条 WS 隧道示意。
- components: Box、Line、Text。
- emphasis: 安全与协作并重。

### workspace-git
- layout: 三列（Git 集成／回合检查点／会话共享），每列两行；底部一行「只读分享链接」脱敏说明。
- components: Box、Text。
- emphasis: 三列等权。

### sec-trust
- layout: 同章节页骨架，序号「04」。
- components: Text、Box。
- emphasis: 序号体量。

### tech-stack
- layout: 八行两列表格（层级｜技术），重点行（Agent 运行时 LangGraph）加暖红强调。
- components: Table、Text。
- emphasis: 表格。

### auth-security
- layout: 六行要点（本地登录/登录保护/JWT/MFA/设备凭证/SSO），每行左标签右说明；MFA 行加暖红强调。
- components: Box、Text。
- emphasis: 层次递进。

### authorization-audit
- layout: 四列（用户组授权/统一闸门/共享资产防护/运行安全），每列两行。
- components: Box、Text。
- emphasis: 列间等权。

### data-control
- layout: 左侧大字号「本地优先 ~/.ydsz-worker/」；右侧四条（控制面/数据面分离、传输安全、备份、无厂商锁定）；底部一行工作区后端枚举（本地/Docker/PG/COS/S3/TOS/WebDAV/E2B 兼容…）。
- components: Box、Text。
- emphasis: 数据主权的视觉锚点。

### observability
- layout: 四块（指标/Prometheus、Langfuse+CLS 双后端、用量分析六视图、审计与配额）；用量块列出六个视图名。
- components: Box、Text。
- emphasis: 成本可视化的价值点。

### quality-baseline
- layout: 三行大数字卡（607 后端测试文件 / 298 前端测试文件 / 197 错误码）+ 一行 CI 双平台与 make all 说明；右侧 i18n 键对齐备注。
- components: Box、Text。
- emphasis: 数字可读，不夸大为质量承诺。

### sec-delivery
- layout: 同章节页骨架，序号「05」。
- components: Text、Box。
- emphasis: 序号体量。

### install-upgrade-backup
- layout: 五步横向流程（安装→初始化→运行→升级→备份），每步下方一行命令或说明；命令用等宽胶囊。
- components: Box、Text、Line。
- emphasis: 一条命令跑起来的路径感。

### deploy-containers
- layout: 左块 docker/（Compose 变体 + Dockerfile）；右块 deploy/（Compose + Helm chart，pgvector/多副本/Ingress）；底部环境变量四个（YDSZ_PORT 等）。
- components: Box、Text。
- emphasis: 部署路径分层。

### models-voice
- layout: 四块（LLM 供应商与模型管理/语音/媒体生成/本地 Embedding）；每块两行；可选依赖命令用小字等宽。
- components: Box、Text。
- emphasis: 供应商自由切换。

### cli-api
- layout: 左侧 CLI 命令族：24 个命令分四组排列（生命周期/业务资源/运维/其他）；右侧 API 三要点（REST+WS、统一错误信封、/api/docs）；底部传输层次说明。
- components: Box、Text。
- emphasis: 开放接口的完整度。

### sec-roadmap
- layout: 同章节页骨架，序号「06」。
- components: Text、Box。
- emphasis: 序号体量。

### release-history
- layout: 横向时间线四个版本节点（v0.1.261020 / v0.2.261222 / v0.3.261223 / v0.4.261223），每节点下 2–3 行要点；当前版本节点加暖红强调。
- components: Box、Line、Text。
- emphasis: 迭代节奏与主线。

### roadmap
- layout: 三列（已完成/进行中/规划中），每列条目列表；进行中的 AgentTeams、知识图谱闭环、移动端内测加状态胶囊；底部边界说明一行。
- components: Box、Text。
- emphasis: 未闭环能力必须显式标注。

### ecosystem-action
- layout: 上半左「合作方式」五条、右「建议 POC 路径」六步编号；下半通栏行动号召与两个链接（install.ydsz.ai、gitee releases）。
- components: Box、Text。
- emphasis: 结尾落在下一步动作。

---

## 三、检查

- 42 个大纲 id 均有对应记录，无遗漏、无孤立记录；页序按 NARRATIVE.md 顺序通读：连续表格页（im-channels / connectors / tech-stack）属于同类查阅任务，保留一致骨架；架构/管线/时间线等关系页均写明了节点与连接含义。
- 色彩 ≤ 4 组、字体族 2 组；正文字号 ≥ 20（注释 16–18）；页脚几何一次定义、跨页复用。
- 素材计划：无素材需求，不存在未决能力问题。
- 渲染检查项（首批页）：中文字体回退与换行、表格行高、时间线与管线图的节点间距。
