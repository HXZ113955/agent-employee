> 历史记录：仅保留当时范围和证据，不代表当前实现。最新状态见[当前实施计划](../实施计划.md)和[最新验收记录](../最新验收记录.md)。

# Python 开源基座接入验收

- 验证日期：2026-10-01 至 2026-10-02（America/Los_Angeles）
- 开发前依据：[接入分析](Python开源接入分析.md)、阶段 01/02、ADR-0009、OpenAPI 事实源
- 实施方式：官方依赖包 + 本项目安全/协议适配，不恢复旧实现，不修改上游源码

## 开源与运行基线

CPython 3.12，uv 锁文件；LlamaIndex Core 0.14.25、File Readers 0.7.0、Qdrant VectorStore 0.10.3、qdrant-client 1.16.2。来源和扩展点见 [THIRD_PARTY](../../python-rag/THIRD_PARTY.md)。固定测试基础设施：Redis 7.4.5、Qdrant 1.16.3；MinIO 由官方固定源码 RELEASE.2025-09-07T16-13-09Z 构建，不能把源码 tag 当作必然存在的公共镜像 tag。首轮发现客户端 1.19.1 版本跨度警告后，已对齐到 1.16.2 并重跑全部测试。

## 已完成验证

| 检查 | 结果 | 证据与范围 |
| --- | --- | --- |
| Ruff + 格式化检查、MyPy | 通过 | `app`、`tests`、`scripts` 静态检查；MyPy 检查 11 个源模块 |
| 最终 Pytest | 36 通过，0 跳过 | [final.xml](../../python-rag/reports/final.xml)，包括 35 项离线与 1 项真实基础设施测试；新增中断索引恢复事件顺序回归；早期 offline.xml 是历史记录 |
| PDF/DOCX/Markdown/TXT | 通过 | 使用官方 Reader/Document，实际生成四种格式并入库 |
| 混合检索、引用与 SSE | 通过 | Qdrant local 引擎实际索引和 RRF；文档/版本/页码/chunk 引用可定位 |
| JWT、轮换、重放/撤销、伪造上下文 | 通过 | issuer/audience/scope/时间/请求 ID、Header 与请求体越权，Redis 共享状态模拟 |
| 租户/KB/用户/部门/active 隔离 | 通过 | 检索前和 dense/sparse/final 查询全部带强制过滤 |
| 对象 URL/哈希与泄漏防护 | 通过 | 非白名单及对象路径拒绝，签名上下文匹配，下载哈希异常不发布，错误不回显敏感输入 |
| 幂等、版本切换、重复删除与任务竞态 | 通过 | 稳定节点 ID；相同逻辑请求返回原 ACK；冲突 409；旧版本不覆盖新版；重复 DELETE 安全；删除撤销此前排队的入库执行，防止旧任务重新发布 |
| 恢复与回调 | 通过（Python 适配层） | Redis 原子 inbox/加密/租约；瞬态失败重试；回调故障重发原 event_id/sequence，索引不重复 |
| Java 回归 | 21 通过 | `mvnw.cmd test -q`，包括 JwtInteropTests、4 项回调 HTTP 和 2 项派发协议用例 |
| 双向跨语言 JWT | 通过 | Java 实际签发被 Python 验证；Python 实际签发被 Java parseCallbackToken 验证（短期夹具仅存 ignored target） |
| 两份 OpenAPI | 通过 | OpenAPI 3.1 格式、路径/operationId、请求模型字段与返回结构校验 |
| 真实 Redis/Qdrant/MinIO | 通过 | 独立端口 16379/16333/19000；实际 MinIO 预签名下载/哈希、Redis 原子 inbox/防重放、Qdrant 索引/跨租户过滤/物理删除，已纳入 final.xml；HTTP 回调接收端仍为测试替身 |
| 后续真实 Java HTTP 文档链路 | 本地 Mock 切片通过 | [7 组联调报告](../../python-rag/reports/java-business-acceptance.json)；独立 MySQL 13306、真实 Java/Python 进程、事务回滚/并发/重启/私有用户过滤；身份与 RBAC 使用合成夹具，详见 [范围](Java持久化与业务联调验收.md) |

## 离线 Mock 评测

2026-10-02 后续扩展验收：[Python 完整性与 RAG 准确性验收](Python完整性与RAG准确性验收.md)。新增 44 个案例并用内存/真实 Qdrant 复测：无答案误接受 12/15（80%），总体引用资源精度 30.34%，质量门禁未通过。新增失租 CAS、同版本安全重放、切分和页码回归；在途 Qdrant 发布竞态仍保留为严格 xfail。下面四例是历史最小链路结果，不能作为当前质量通过结论。

[mock-evaluation.json](../../python-rag/reports/mock-evaluation.json)：4 个合成用例全部通过，跨租户返回 0；P50/P95 实测值见报告。仅为单机微型词面回归样本，不能据此推断生产延迟、语义召回或真实问答质量。Provider 为 sklearn 哈希 Mock，外部模型成本 0；真实语义 recall 与生成 faithful 指标未测。

## 尚未完成的边界

1. 默认 Mock 保持文档要求的外部模型评审门禁。后续真实 DeepSeek LLM 仅获准用于合成 dev/test 并完成联网测试，见 [实测](../DeepSeek接入与实测.md)。BGE-M3、真实 Embedding/Reranker、模型迁移和业务数据外发尚未启用，当前不能宣称完整真实 RAG 质量评测通过。
2. Java 拥有任务事实源。后续已实现 MySQL 文档首版/任务/事件事务、MinIO 写入、持久化派发和真实 HTTP 接入，进展见 [业务联调验收](Java持久化与业务联调验收.md)。登录/Refresh Token 与既有成员/KB 管理仍使用内存适配器，审计、超时对账和生产上传尚未完成，不能宣称完整业务验收完成。
3. 仅验证 Python 向量删除；MySQL、MinIO、Redis 和审计的完整租户/文档删除编排由 Java 后续实现。本轮 MinIO 操作仅是合成测试资源清理。
4. mTLS、存储加密、保留策略调度、生产解析沙箱、生产容量/高可用均不由本地测试证明。Linux 子进程有资源上限；Windows 本地没有 OS 强制内存限制。
5. 执行 inbox/outbox 自最后保存起默认 24h TTL，持续回调重试可续期；幂等键从受理起固定 24h。过期任务恢复与对账由 Java 负责。Redis 稳定加密密钥必须跨重启保留；安全 jti 注册表是全局身份索引，不保存租户业务内容。

阶段 00/01/02 的全部验收仍不能整体标记为完成；本轮交付的是具备自动化安全与恢复验证的开源 Python Mock 基座。
