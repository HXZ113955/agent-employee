# ADR-0009：Python 开源基座与旧实现退役

- 状态：Accepted；实施选型固定为 LlamaIndex Core 0.14.25、File Readers 0.7.0、Qdrant VectorStore 0.10.3
- 日期：2026-10-01
- 决策来源：项目负责人要求 Python 基于高质量开源项目修改，先清除当前实现
- 取代：[ADR-0008](0008-RAG框架选型.md) 的自研流水线决策

## 决策

1. 当前 Python 自写服务整体退役，包括本轮新增的 JWT、Redis 状态代码和测试。活动 `python-rag` 只保留重建说明。
2. 退役目录移动到 `.local-backups/python-rag-retired-20261001-2218/`，Git 忽略；构建、测试和运行不得扫描或加载该目录。
3. RAG 解析、切分、索引、检索、模型编排优先复用高质量开源基座，不继续扩展自研流水线。需要修改上游时记录原仓库、固定 tag/commit、许可证和补丁；不直接复制不明来源的示例工程。
4. Java 对外入口、数据所有权、服务 JWT、MinIO、Qdrant 和接口契约继续遵循阶段 01。开源框架的默认鉴权或工作空间不能自动视为满足本项目租户隔离要求。
5. 原 Python 测试记录只证明退役实现的历史行为，新基座必须重新验证跨租户、重放、密钥隔离、回调、幂等、失败恢复与删除。

## 候选评估

| 候选 | 上游与许可证 | 本项目适配判断 |
| --- | --- | --- |
| LlamaIndex（首选候选） | [官方仓库](https://github.com/run-llama/llama_index)、[Core 元数据](https://github.com/run-llama/llama_index/blob/main/llama-index-core/pyproject.toml)，MIT，支持 Python 3.12 | 聚焦文档 RAG，可按组件引入 Core、文件 Reader 和 Qdrant 集成；适合保留 Java 业务边界 |
| Haystack（备选） | [官方仓库](https://github.com/deepset-ai/haystack)、[项目元数据](https://github.com/deepset-ai/haystack/blob/main/pyproject.toml)，Apache-2.0，支持 Python 3.12 | 显式 Pipeline 与组件适合编排；仍需验证 Qdrant、解析器和权限过滤适配成本 |

已完成 LlamaIndex 官方组件接入、版本锁定及离线安全/恢复测试；未修改上游源码，使用项目适配类扩展。复用边界见 [THIRD_PARTY](../../python-rag/THIRD_PARTY.md)，验证结果见 [验收报告](../archive/Python开源接入验收.md)。真实模型质量、完整 Java 任务联调与生产安全仍需单独验收。

## 后续验收

- 上游版本/提交与许可证可追溯，依赖由 Python 3.12 和 uv 锁定。
- 首先验证官方最小解析、索引、查询链路，再做本项目协议适配。
- 强制授权过滤入口覆盖所有检索、删除和重建索引路径；框架默认路径不得绕过。
- 全部阶段 01/02 的验收用新基座重新执行。
