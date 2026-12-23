# 文档导航

项目说明统一阅读中文 [README](../README.md)；版本变更见 [CHANGELOG](../CHANGELOG.md)（另有 [中文变更日志](../CHANGELOG_CN.md)），贡献者与问题反馈致谢见 [ACKNOWLEDGMENTS](../ACKNOWLEDGMENTS.md)。

## 使用与接入

| 目标 | 入口 |
|---|---|
| 在 Python 中保存与召回记忆 | [快速开始](../README.md)，[公共 API 示例](../examples/basic_usage.py) |
| 纠正决策并追溯历史 | [SQLite 决策冲突演练](../examples/decision_conflict_walkthrough.py) |
| 接入 Agent、OpenClaw、Hermes 或编码终端 | 集成指南：[English](integrations.md) · [中文](integrations_CN.md) |
| 判断某项改动应归属记忆、Harness 还是工作台 | [仓库归属（英文）](../AGENTS.md#repository-ownership-and-collaboration)，[集成全景](agent/PROJECT_MAP.md#repository-integration-map) |
| 旧包名或旧路径安装升级 | [更名迁移说明](integrations_CN.md#更名与已有安装迁移) |
| 备份、精简或回滚 checkpoint 格式 | [Checkpoint 维护（英文）](../CONTRIBUTING.md#checkpoint-maintenance) |
| 核对已支持能力与已知缺口 | [已知风险（英文）](agent/KNOWN_RISKS.md) |

## 理解与维护代码

建议按项目地图、关键决策、测试矩阵的顺序阅读；接续具体任务时查阅 HANDOFF。以下工程文档统一维护英文原文作为单一事实来源：

| 文档 | 内容 |
|---|---|
| [PROJECT_MAP](agent/PROJECT_MAP.md) | 模块入口、公共 API、写入/召回链路、仓库归属与存储边界 |
| [Memory configuration](agent/PROJECT_MAP.md#memory-configuration) | 召回阈值与数量上限、捕获/抽取默认值与 Codex hook 设置 |
| [DECISIONS](agent/DECISIONS.md) | 稳定 ADR 编号、设计原因、代价与替代关系 |
| [TEST_MATRIX](agent/TEST_MATRIX.md) | 按变更范围划分的验证命令、可选环境与验证限制 |
| [KNOWN_RISKS](agent/KNOWN_RISKS.md) | 当前限制、触发条件与缓解方式 |
| [GLOSSARY](agent/GLOSSARY.md) | 核心术语与易混淆概念 |
| [README_AUDIT](agent/README_AUDIT.md) | 对外声明与实现的一致性核对 |
| [HANDOFF](agent/HANDOFF.md) | 待接续任务、验收标准与未决问题 |

贡献与分支流程见 [CONTRIBUTING](../CONTRIBUTING.md)，Agent 工作规则见 [AGENTS](../AGENTS.md)。

## 维护与语言约定

- 工程文档（`AGENTS.md`、`CONTRIBUTING.md`、`docs/agent/`）保持英文单一事实来源。
- `README.md` 统一只保留中文一份，不再维护独立的 `README_CN.md`；变更公开契约、命令或示例时直接同步更新 `README.md`。
- 安装、配置与排错细节放在集成指南中；插件 README 保持简短的安装分发入口。
- 实现事实放入项目地图，设计原因放入 ADR，限制放入已知风险，验证方法放入测试矩阵。
