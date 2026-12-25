# 当前项目文档

> 更新时间：2026-12-25。本文件只做索引和职责划分；同一主题只在一个文档维护。当前状态与设计意图分开：设计文档不记录逐轮验收计数。

## 当前状态与验收

| 文档 | 唯一维护内容 |
| --- | --- |
| [实施计划](./实施计划.md) | 当前能力、开发顺序和整体阻塞 |
| [最新验收记录](./最新验收记录.md) | 实际执行证据、环境、通过/失败/未执行范围 |
| [技术债清单](./技术债清单.md) | 尚未解决的问题及通过要求 |

## 接口与验证

| 文档 | 唯一维护内容 |
| --- | --- |
| [Java 接口与返回数据](./后端接口与返回数据.md) | Java 公共调用约定、字段、错误、实例和实际限制 |
| [Python 内部接口](./Python内部接口与返回数据.md) | 服务身份、RAG 请求/返回、SSE 和内部调用边界 |
| [接口同步确认清单](./接口同步确认清单.md) | 由 OpenAPI 自动生成的操作状态、成功 Schema、Vue 映射 |
| [验收报告格式](./后端验收报告格式.md) | 报告一致性检查规则与结论边界 |
| [DeepSeek 接入与实测](./DeepSeek接入与实测.md) | DeepSeek 配置约束及原始日期的有限合成证据 |

## 模块入口

| 模块 | 文档 |
| --- | --- |
| Java API | [架构](../java-api/ARCHITECTURE.md) · [README](../java-api/README.md) |
| Python RAG | [README](../python-rag/README.md) |
| Vue 前端 | [README](../frontend/README.md)，包含页面行为、对接约定和浏览器验收边界 |
| 数据迁移 | [数据库说明](../java-api/src/main/resources/db/README.md) |
| 机器契约 | [契约说明](../contracts/README.md) · [Java OpenAPI](../contracts/openapi/java-api.yaml) · [Python OpenAPI](../contracts/openapi/python-rag.yaml) |

## 设计与决策

- [总体文档](./总体文档.md)：架构、隔离与权限、任务模型、RAG 链路、AI 工具边界和阶段门禁。原阶段 00–06 的设计内容已合并到该文件。
- [ADR 索引](./adr/README.md)：已提出的架构决策及状态。
- 历史评审见 [架构评审](./archive/架构评审.md)。它保留 2026-09-29 的原始结论，不作为当前状态依据。

## 历史资料

旧实施流水、重复验收/准入/前端计划已移到 [历史目录](./archive/README.md)。历史文件不再更新当前状态，原始 JSON/XML 报告按日期或批次保留。

## 维护规则

- 当前能力、计数和未完成范围只更新 [实施计划](./实施计划.md)、[最新验收记录](./最新验收记录.md) 和 [技术债清单](./技术债清单.md)，不在设计文档重复维护。
- 接口变更先修改 OpenAPI 和实现，再在 `frontend` 执行 `npm run contracts`，更新行为说明和验收记录；`npm run contracts:check` 同时检查类型、响应 Schema 和自动接口清单。
- 文档本地链接、生成契约版本由 `python-rag/scripts/check_project_docs.py` 检查。
- 验收原始 JSON/XML 按日期或批次保留，禁止覆盖历史后再称其为新证据。
