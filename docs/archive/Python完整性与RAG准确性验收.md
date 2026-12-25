> 历史记录：仅保留当时范围和证据，不代表当前实现。最新状态见[当前实施计划](../实施计划.md)和[最新验收记录](../最新验收记录.md)。

# Python 完整性与 RAG 准确性验收

验证日期：2026-10-02（America/Los_Angeles）。本次检查活动 `python-rag/app`、OpenAPI 和阶段 02 要求，并运行真实解析、LlamaIndex、Qdrant 检索、Worker 和 Redis 恢复路径。Provider 保持 `mock-char-hash-v1`，未启用外部模型。

同日后续已按项目负责人提供的凭证接入真实 DeepSeek，限定合成 dev/test，见 [DeepSeek 接入与实测](../DeepSeek接入与实测.md)。本报告下述 44 案例与 75 项测试是接入前的 Mock 验收快照；Embedding/Reranker、完整 RAG 门禁及在途发布竞态的限制继续保留。

## 验收结论

Python Mock 基座的接口、安全边界、解析和恢复路径已增加回归验证，但 **Python 阶段 02 尚不完整，RAG 准确性质量门禁未通过**。原先两篇文档、四个用例的通过结果只能证明最小词面链路，不能证明缺证据拒答、引用相关性或语义检索能力。

本次指标以 [44 案例评测集](../../python-rag/evaluation/accuracy_cases.json) 为依据；内存结果见 [accuracy-evaluation.json](../../python-rag/reports/accuracy-evaluation.json)，真实 Qdrant 结果见 [accuracy-evaluation-live.json](../../python-rag/reports/accuracy-evaluation-live.json)，完整性测试见 [python-completeness.xml](../../python-rag/reports/python-completeness.xml)。

最终静态检查：Ruff 与格式检查通过（30 个 Python 文件），MyPy 通过（11 个 app 模块）。最终 Pytest：**75 passed、1 strict xfailed**，没有因未启动基础设施而跳过的测试；包含真实 Redis/Qdrant/MinIO 往返、真实 Redis CAS 和真实 Qdrant 已发布重放三项。xfail 对应已复现但尚未修复的在途发布竞态，不算验收通过。测试保留一条既有 Starlette TestClient 弃用警告。本次未改 Java 业务代码，原 Java/双服务业务验收结果属于上一轮证据。

## 已修复的完整性问题

| 问题 | 修复及验证 |
| --- | --- |
| 旧 Worker 失去租约后仍将新 Worker 的 SUCCESS 覆写为 FAILED，并丢失事件；迟到回调 ACK 可回退投递位置 | 每次 inbox/outbox 保存以 Redis Lua 或内存锁同时校验租约所有者与加密快照 CAS；失租不再写 FAILED。覆盖接管、陈旧快照、TTL 过期防复活和迟到回调，另在真实 Redis 验证 Lua |
| 同版本重试先 upsert `active=false`，中断会撤回已发布证据 | 已发布版本先核验稳定 ID、节点文本、资源/来源/ACL/模型元数据，匹配时保持原发布状态；损坏记录拒绝成功确认。同版本改变内容、来源或 ACL 返回 409，需新文档版本；独立 UPDATE_VISIBILITY 尚未实现 |
| 文件名元数据消耗文本切分预算；合法长文件名入库失败，重命名改变 chunk 边界 | 切分前排除来源/页码元数据，chunk 边界仅由正文决定；小 chunk 配置和长文件名回归通过 |
| 合法 PDF 罗马数字页标导致解析失败，自定义数字页标生成错误引用页码 | PDF 使用从 1 起计的物理页序号；TXT/DOCX/Markdown 沿用 page=1 的约定，多 Markdown section 不伪造物理页 |

新增回归分布在 [Worker fencing](../../python-rag/tests/test_worker_fencing.py)、[索引完整性](../../python-rag/tests/test_index_completeness.py)、[PDF 页标](../../python-rag/tests/test_parse_completeness.py)、[真实 Redis fencing](../../python-rag/tests/test_live_fencing.py)。已有中断恢复测试改为持有真实执行租约后保存事件。

## 准确性评测口径

20 条合成文档记录，包含旧版/新版、相同 doc_id 的不同租户和 KB、USER/DEPARTMENT 可见范围、中英文、相近制度编号、多文档证据、长文档及恶意指令片段。共 44 个案例：36 个 gate（21 个有答案、15 个无答案）和 8 个语义/跨语言 probe。没有按 Mock 表现修改人工标签或 0.08 重排阈值。

每例实际执行 `Engine.retrieve(top_k=5)` 和独立的 `Engine.chat(top_k=5)`。文档排名按 `(tenant, kb, doc, version)` 去重，报告 Hit/Recall/Precision/MRR/nDCG@1/3/5。最多五个返回片段可能来自少于五篇文档；这些是同一次候选池的排名指标，不代表分别请求 `top_k=1/3` 会获得相同候选。Precision@k 分母固定为 k；排名指标仅以有答案案例为分母，无答案指标另列分母。

引用结构正确与引用内容相关分开统计：逐个 chunk_id 从 Qdrant 独立读取实际 point，核对资源、页码、来源、模型、active、可见性和文本；同时核对 chat 引用。有效且可授权的无关文档属于准确性失败，不计为租户泄露。

严格 gate 要求有答案问题 Top1 相关、Top5 找齐所有相关文档、期望证据完整且所有 chat 引用相关；无答案问题必须没有候选/引用并返回 `NO_RELIABLE_EVIDENCE`。指标明细与失败案例全部保留在 JSON。

## 本次质量结果

内存与真实 Qdrant 的 44 个案例资源排名、指标和质量判断完全一致；共 36 个 chunk（35 active、1 inactive），19 个当前有效文档资源。

| 指标 | 36 个 gate | 8 个 probe |
| --- | --- | --- |
| 有答案 / 无答案分母 | 21 / 15 | 8 / 0 |
| 有答案 Hit@1 | 100% | 37.5% |
| 有答案 Recall@5 | 100% | 43.75% |
| 无答案正确拒答 | 3/15（20%） | 不适用 |
| 无答案误接受 | 12/15（80%） | 不适用 |
| 有答案案例宏平均引用资源精度 | 30.48% | 30.00% |
| 严格证据质量要求通过 | 5/36 | 1/8 |
| 授权/有效版本泄露、引用结构错误 | 0、0 | 0、0 |

总体宏平均引用资源精度为 30.34%（29 个有答案案例）。gate 的 Top3 召回与期望证据覆盖均为 100%，但 19/21 个正例还夹带无关引用；这与无答案误接受共同导致严格质量门禁失败。真实 Qdrant gate 检索 P50/P95 为 23.91/40.69ms，仅作本次本机基线。

基础正例的命中不能抵消无答案误接受和无关引用。质量门禁失败的主因是字符哈希的词面相似度：共用“报销、审批、制度”等词汇即可越过 0.08 阈值；同义表达和跨语言缺少可靠语义对应。

Mock chat 只返回固定提示与检索引用，不生成事实答案。`semantic_model_quality`、`semantic_recall`、`generation_faithfulness` 保持 `null`，`real_rag_quality=not_evaluated`。恶意片段案例只验证固定 Mock 响应边界，不能证明真实 LLM 抗注入。延迟为合成单机样本，不证明生产容量；外部模型调用成本为 0。

## 尚未完成的 Python 边界

1. **跨存储发布 fencing 未解决。** Redis 可以拒绝失租 Worker 的任务/事件写入，却不能取消已经发往 Qdrant 的请求。旧 activation 请求在租约转移后完成，可能使旧版和新版同时 active。该时序回归保留为严格 xfail；不能据正常版本切换通过宣称多实例发布原子安全。两次 `set_payload` 之间也可能暂时无 active 版本，显式重试恢复已验证；Java 当前版本兜底及生产恢复/对账仍需补齐。
2. **质量门禁未通过。** 缺证据拒答、引用相关性与语义检索不足；BGE-M3、真实 Embedding/Reranker/LLM、模型迁移及业务语料评测尚未启用。
3. **结构化解析和定位不完整。** 尚无标题/段落位置结构、表格/代码块/列表单独策略、可配置最小有效片段长度；只过滤空白。无 OCR 承诺，DOCX/Markdown/TXT 的 page=1 不是物理分页定位。
4. **观测与接口说明有差距。** payload 未记录 embedding 生成时间；未记录分阶段候选数。`/rag/retrieve` 按当前 OpenAPI 返回 Citation 与总耗时，尚无阶段说明要求的片段正文及过滤摘要。
5. **生产边界未验证。** mTLS、存储加密、保留调度、生产解析沙箱、容量/高可用及完整业务删除不由本地测试证明。Windows 无 OS 强制内存限制；Java 仍拥有任务事实源。
6. **TTL 需准确理解。** 幂等键从首次受理起固定 24h；执行 inbox/outbox 从最后成功保存起计算 24h，持续重试可能续期。记录真正过期后的恢复和对账由 Java 负责，稳定 Redis 加密密钥须跨重启保留。

ADR-0005/0007 正文仍为 Proposed，阶段文档此前“已 Accepted”的表述与正文不一致；采用其 Mock 技术方案和通过实现测试不等于完成架构审批。

## 复现命令

在 `python-rag` 目录运行：

```powershell
uv run ruff check app tests scripts
uv run ruff format --check app tests scripts
uv run mypy app
uv run pytest -q --junitxml=reports/offline.xml
uv run python -m scripts.evaluate_accuracy
uv run python -m scripts.evaluate_accuracy --require-quality-gates
```

默认评测命令返回 0 只表示报告生成且安全/引用结构通过，JSON 的 `quality_status=failed` 仍代表质量不通过。严格命令本次应返回 1，不能改成忽略错误来宣称验收完成。

```powershell
docker compose -p agentemployee-pytest -f tests/compose.yml up -d
uv run python -m scripts.wait_infra
$env:RUN_LIVE_INFRA = "1"
uv run pytest -q --junitxml=reports/python-completeness.xml
uv run python -m scripts.evaluate_accuracy --qdrant-url http://127.0.0.1:16333 --output reports/accuracy-evaluation-live.json --require-quality-gates
docker compose -p agentemployee-pytest -f tests/compose.yml down
```

测试和评测只使用独立端口及随机临时 collection/租户/桶；运行结束清理自己的资源。本次不将阶段 00/01/02/03 整体标记为完成。
