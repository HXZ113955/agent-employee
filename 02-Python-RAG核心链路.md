# 阶段 02：Python RAG 核心链路

## 1. 阶段目标

完成一个可被 Java 调用的 FastAPI RAG 服务，支持文档解析、切分、Embedding、Qdrant 入库、混合检索、重排、问答和引用溯源。该阶段重点验证检索质量与权限过滤，不实现完整的用户和租户管理。

## 2. 前置依赖

- 阶段 01 的服务 JWT、租户上下文和 API 错误契约。
- MinIO 的文件读取凭证和对象 Key 规范。
- 已选定 Embedding、Reranker 和 LLM Provider，开发环境可使用 Mock Provider。

## 3. 任务拆分

### 3.1 文档解析

- MVP 支持 PDF、DOCX、Markdown、TXT，并明确不支持的格式。
- 读取 MinIO 对象，不接受来自客户端的任意本地路径或 URL。
- 校验文件大小、页数、解析时长和内存占用。
- 保留标题、页码、段落位置、来源文件和文档版本。
- 解析器运行在资源受限环境；失败时返回可定位的错误码。

### 3.2 文本切分

- 优先按标题和段落切分，再使用固定长度兜底。
- 配置 chunk size、overlap、最小有效长度和空白过滤。
- 对表格、代码块和列表制定单独策略。
- 每个 chunk 生成稳定的 `chunk_id`，同一文档重复处理必须幂等。

### 3.3 Embedding 与向量入库

- 记录 `embedding_model_version`、向量维度和生成时间。
- Qdrant payload 至少包含：`tenant_id`、`kb_id`、`doc_id`、`chunk_id`、`visibility`、`department_id`、来源和页码。
- 为租户、知识库、文档和可见范围字段创建 payload index。
- 设计单集合多租户方案；达到容量阈值后再评估按租户或客户拆分集合。
- 使用批量写入、超时、重试和幂等 upsert。

### 3.4 检索与问答

- 向量检索和关键词检索生成候选集。
- 使用 Reranker 对候选集排序，并记录检索耗时和候选数量。
- 检索前强制合并服务 JWT 中的 `tenant_id`、`kb_ids` 和可见范围过滤。
- Prompt 明确区分系统指令、用户问题和文档内容，防止文档内容覆盖系统约束。
- 没有可靠证据时返回“无法从知识库确认”，不能编造引用。
- 返回回答、引用文档、页码、chunk_id、检索分数和模型版本。

## 4. 内部接口

### `POST /rag/documents`

用途：处理一个文档版本。

请求核心字段：`task_id`、`tenant_id`（来自 Token）、`kb_id`、`doc_id`、`object_key`、`document_version`、`idempotency_key`。

响应：接收结果、当前阶段、预计进度和 `request_id`。处理进度通过 Java 回调报告。

### `POST /rag/retrieve`

用途：只执行检索，不调用 LLM。返回候选片段、来源、分数、过滤条件摘要和耗时。

### `POST /rag/chat`

用途：执行检索增强问答。支持同步响应和 SSE 流式响应，必须返回引用列表。

### `POST /rag/reindex`

用途：按文档版本、知识库或 Embedding 版本重建索引。必须支持批次号、进度、暂停和失败重试。

## 5. 评测与观测

- 建立包含事实问答、无答案问题、权限边界问题和长文档问题的离线评测集。
- 记录 TopK 召回率、引用准确率、回答忠实度、拒答率、P50/P95 延迟和单次成本。
- 每次切换 Embedding、Reranker 或 LLM 后重新评测并记录版本。
- 指标按租户、知识库、模型和文档类型分组，但日志不得泄露敏感原文。

## 6. 输出物

- FastAPI 服务和 OpenAPI 文档。
- 解析、切分、Embedding、检索和问答模块。
- Qdrant Collection、Payload 和索引初始化脚本。
- Prompt 模板、模型配置和版本记录。
- 离线评测集及首轮基线结果。
- 失败重试、删除和重建索引说明。

## 7. 验收标准

- 至少支持 PDF、DOCX、Markdown、TXT 的正常入库或明确返回不支持原因。
- 同一文档重复提交不会产生重复 chunk。
- 租户 A 的检索永远不能返回租户 B 的 chunk。
- 问答结果包含可打开或可定位的文档引用。
- 删除和重建索引可重复执行，失败后可以继续处理，不产生无法清理的孤儿向量。
