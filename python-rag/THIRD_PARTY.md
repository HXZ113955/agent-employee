# 开源基座与修改边界

使用官方发布的依赖包，固定解析结果见 `uv.lock`；未复制、修改或 vendoring 上游仓库源码。项目适配器由本仓库维护。

| 组件 | 固定版本 | 来源 | 许可证 | 使用位置 |
| --- | --- | --- | --- | --- |
| LlamaIndex Core | 0.14.25 | [官方仓库](https://github.com/run-llama/llama_index) | MIT | Document、SentenceSplitter、VectorStoreIndex/Retriever、ResponseSynthesizer、MockLLM、CustomLLM/structured_predict |
| LlamaIndex File Readers | 0.7.0 | 同上（官方 integrations/readers） | MIT | PDFReader、DocxReader、MarkdownReader |
| LlamaIndex Qdrant VectorStore | 0.10.3 | 同上（官方 integrations/vector_stores） | MIT | 点构建、批量写入、节点序列化/重建 |
| Qdrant Client | 1.16.2 | [官方仓库](https://github.com/qdrant/qdrant-client) | Apache-2.0 | 与测试服务端 1.16.3 对齐；dense/sparse、RRF、payload index、过滤、版本切换与删除 |
| scikit-learn | 1.9.1 | [官方仓库](https://github.com/scikit-learn/scikit-learn) | BSD-3-Clause | 离线 Mock 哈希向量与词面重排，不代表训练模型 |

LlamaIndex 主仓库许可证：[LICENSE](https://github.com/run-llama/llama_index/blob/main/LICENSE)。发布时保留依赖包自带许可证，全部传递依赖及源码包哈希可在锁文件中追溯。

## 上游扩展点

`app/engine.py` 的 `AuthorizedQdrantStore` 继承官方 QdrantVectorStore，仅扩展：

1. `_build_points`：上游使用 `doc_id` 保存字符串 reference ID，本项目恢复 int64 文档 ID，以符合契约和精确过滤。
2. `query/aquery`：必须提供验证后的 ServiceContext；dense 和 sparse 的 prefetch、最终 RRF 查询都带租户/KB/可见性/active 过滤。
3. 结果解析仍使用上游 `parse_to_query_result`，入库仍使用上游 `add`，查询编排仍使用上游 Retriever。

`app/providers.py` 只是 LlamaIndex BaseEmbedding 的离线 Mock 适配器，不下载 BGE-M3 权重。`app/llm.py` 通过官方 CustomLLM 和 structured_predict 接入真实 DeepSeek；现有 httpx 承担有界传输，不修改上游代码或新增依赖。默认仍使用 Mock；合成 dev/test 接入范围见 [ADR-0010](../docs/adr/0010-DeepSeek合成测试接入.md)，不能据此宣称真实语义检索或整体 RAG 质量通过。

## 升级与回滚

升级必须一起校验上游点字段、序列化、混合查询接口、四种 Reader、跨租户和 active 过滤。保持旧 collection 不被新维度写入；模型迁移使用新 collection，完成评测后再由 Java 编排切换。回滚同时恢复 `pyproject.toml` 与 `uv.lock`，并指向对应 collection。
