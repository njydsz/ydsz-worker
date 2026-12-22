# 阶段 2 · 控制台页面设计规范

> 范围：登录后全部控制台页面（路由见 `dashboard/src/routes/index.tsx`）。基于阶段 1 令牌与外壳。
> 基线：Receipt `design-spec` stage2 / stage3 的「模板分类 + 逐页要点 + 跨页约定」写法。
> 状态：规范已确认；存量页面按本文逐步收敛（非一次性重写）。

---

## 0. 通用布局约定

除全屏页外，所有页面共用同一骨架：

```
┌─ 顶栏（56px，全局） ────────────────────────────────────────────┐
├─ 内容区 (.main) ───────────────────────────────────────────────┤
│  页头 .page-head                                                 │
│    · 左：标题(19) + 副标题(12.5, --fn-text-quaternary)           │
│    · 右：主操作按钮（每屏仅一个 primary）                        │
│                                                                  │
│  筛选条 .filter-bar（可选，控件高 32，右「重置 / 查询」）        │
│                                                                  │
│  卡片 .card                                                      │
│    · 卡头：标题(14,600) + hint(11.5) + 卡内操作（≤2）            │
│    · 卡体：统计卡 / 表格 / 表单 / 只读区块                       │
│                                                                  │
│  分页 .pager（可选，「共 N 条」+ 页码 + 上/下一页）              │
└──────────────────────────────────────────────────────────────────┘
```

统一改动原则：
1. 卡片顶部大段灰字说明改为副标题 / hint / notice，不占版面。
2. 卡头操作不超过 2 个；更多动作用文字链接收进表格行内。
3. 数字列一律右对齐 + tabular-nums。
4. 状态统一 pill：启用绿 / 停用灰 / 待处理橙 / 管理域蓝 / 异常红。
5. 空态必须给出下一步动作；加载态保留骨架或「加载中…」。
6. 超宽表格外层横向滚动，不撑破页面。

---

## 1. 页面模板分类（5 类）

| 类别 | 版式特征 | 适用页面 |
|---|---|---|
| A 驾驶舱 | 指标卡 + 图表 + 只读表 | TokenUsage `/token-usage`、Experts 概览区 |
| B 标准列表 | 筛选条 + 单表 + 分页 + 弹窗 CRUD | Experts、SkillPackages、KnowledgeBases、CronJobs(`/tasks`)、Admin Users / Storage / Plugins |
| C 批量数据表 | 筛选 + 批量操作条 + 多选表 + 导入导出 | KnowledgeBases 文档、Models `/admin/models` |
| D 配置 / 流程 | 开关卡 + 表单 + 记录表 + 详情 | Connectors、Bridge、Personalization、AgentConfig、AdvancedSettings、Security |
| E 全屏工作台 | 自管多栏，无内容区内边距 | Chat、Workbench(Terminal/Browser)、Market、RemoteDesktop |

---

## 2. 逐页要点

### 2.1 对话 `/chat`（E · 三栏）
- 左：会话 / 记录 rail（深色列表面，见 stage1 §7）；中：消息流（助手气泡毛玻璃渐变 `--fn-assistant-bubble-*`）；右：历史 / 预览 dock（可拖拽文件、Trajectory Inspector）。
- 输入区：附件、slash、语音、推理菜单；发送态禁用重复提交。
- 空态：欢迎语 + 快捷入口，不给冷冰冰的「暂无数据」。

### 2.2 专家 / 市场 `/experts`、`/market`（A/B）
- 页头：标题 + 副标题（启用数 / 全部）+ 主操作「新建专家」。
- 卡片网格：封面图标（品牌 ramp 或专家色）、名称、简介、状态 pill、启用开关；hover 浮起 `--fn-shadow-brand`。
- 市场：分类筛选 + 搜索；安装模板走抽屉 / 弹窗，成功后 toast。

### 2.3 技能包 / 连接器 `/skill-packages`、`/connectors`（B/D）
- 列表：名称 / 来源 / 版本 / 状态 / 操作（安装、启用、卸载、详情）。
- 连接器：凭据加密存储；测试连接用 loading + 结果 notice；危险解绑二次确认。

### 2.4 知识库 `/knowledge-bases`（C）
- 主区：知识库卡（文档数 / 嵌入模型 / 状态）+ 新建。
- 文档表：上传进度、向量化状态 pill、失败重试；批量选择 + 删除二次确认。
- ONNX 模型下载 / 激活走配置卡，进度可见。

### 2.5 个性化 `/personalization/*`（D）
- 子页签：SOUL / 技能 / 工具 / 插件 / 子代理 / 频道 / MBTI / 记忆。
- 表单分区卡片化；开关变更即时标记「待保存」，保存前不生效；危险项二次确认。

### 2.6 任务 `/tasks`（CronJobs）（B）
- 表：名称 / 触发规则 / 上次·下次执行 / 状态 / 操作（立即执行、编辑、停用、删除）。
- 「立即执行」乐观反馈 + 运行记录抽屉；失败原因可见。

### 2.7 用量 `/token-usage`（A）
- 顶部统计卡（请求数、Token、费用估算）+ 时间范围切换。
- 趋势图主系列用 `--brand-500`，辅助 `--brand-300`；明细表可展开。

### 2.8 工作台 `/workbench/*`（E）
- 终端：等宽字体、深色面板独立令牌（`--fn-bg-code`），提示符与输出分层。
- 浏览器：地址栏 + 标签页；AI 侧栏复用 `--side-*` 语义但跟随画布主题。

### 2.9 远程桌面 `/remote-desktop/*`（E）
- 全屏画布 + 侧栏设备列表；连接状态 pill（在线 / 离线 / 连接中）；危险操作（重启、卸载）红色 + 二次确认。

### 2.10 管理 `/admin/*`（B/D）
- users / storage / plugins / models / advanced / security：统一「页头 + 筛选条 + 卡/表 + 弹窗」。
- 角色 / 权限类布尔列用 pill（是 / 否、内置 / 自定义）；密钥类默认脱敏 + 复制。

### 2.11 设置窗（SettingsWindow）
- 独立右侧窗（advanced / bridge / models / updates / token-usage 等）：页头 + 分区卡 + 底部操作条。
- 更新检查：状态胶囊（stage1 §5）；可用更新用品牌色行动点。

---

## 3. 跨页共用改造点

1. **页头**：统一 19px 标题 + 12.5px 副标题；右侧主操作唯一。
2. **筛选条**：统一 `.filter-bar`，控件高 32，查询 / 重置右对齐。
3. **表格**：数字右对齐；行内操作文字链接化；状态 pill。
4. **卡片**：标题 14px + hint；去除卡内大段说明。
5. **弹窗 / 抽屉**：宽度节奏（默认 480–560，详情 640–780）；底部操作右对齐；危险动作红色。
6. **空态 / 加载态**：全部补齐，空态给下一步。
7. **图标**：全部 Lucide 线性图标，移除 emoji。
8. **权限可见性**：无权限菜单不下发、路由不可达；页面不提供半可用入口。

---

## 4. 实施顺序

1. 先补共享层：`.page-head` / `.filter-bar` / `.stat` / `.pill` 的统一实现（可在 `styles/` 新增 `console.css`，与 antd 覆盖分离）。
2. 按「简单 → 复杂」逐页改造，每页独立可回退：
   - 第一批（B）：Experts、SkillPackages、CronJobs、Admin Users/Storage/Plugins；
   - 第二批（A/C）：TokenUsage、KnowledgeBases、Models；
   - 第三批（D）：Connectors、Bridge、Personalization、AdvancedSettings、Security；
   - 第四批（E 收尾）：Chat / Workbench / RemoteDesktop 的细节打磨（这三页本就自管布局，只做令牌与对比收敛）。
3. 每批完成即跑 `npx tsc -b && npx vitest run`；全部完成后统一目视验收明 / 暗 × classic / minimal。
4. 路由 meta、权限码、接口契约保持不变。
