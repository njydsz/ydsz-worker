# Changelog

本文件记录项目的所有重要变更。

格式遵循 [Keep a Changelog](https://keepachangelog.com/en/1.1.0/)；版本号采用 `X.Y.YYMMDD`（发布批次 + 构建日期），与镜像 tag / Git tag 保持一致。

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
