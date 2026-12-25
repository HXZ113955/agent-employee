> 历史记录：仅保留当时范围和证据，不代表当前实现。最新状态见[当前实施计划](../实施计划.md)和[最新验收记录](../最新验收记录.md)。

# Python 开源接入分析（开发前）

日期：2026-10-01。依据：阶段 00/01/02、ADR-0004/0005/0006/0007/0009、两份 OpenAPI。

## 已确认的实施边界

- 使用 LlamaIndex Core、官方文件 Readers 和 Qdrant VectorStore；通过固定依赖和锁文件复用上游实现，不恢复退役代码。
- Python 3.12 + uv；FastAPI 只提供内部 HTTP 服务。Java 独占用户、租户、任务事实源和 MySQL。
- 新增项目代码限于协议、安全、对象访问、授权过滤、版本切换与 Worker/回调适配；解析、切分、向量存储和问答组件使用上游。
- 在没有外部模型数据评审和凭证时使用明确标识的离线 Mock Provider，禁止把 Mock 评测当作真实模型质量。
- 采用 ADR-0005 的 active/可见性约束、ADR-0006 的签名预签名 URL（Python 零 MinIO 凭证）、ADR-0007 的 Qdrant dense+sparse 混合存储方向。

## 契约缺口与处理

| 缺口 | 开发处理 |
| --- | --- |
| reindex 未携带 task_id，无法产生要求的任务确认 | 在契约中补充 task_id；UPSERT/REINDEX 要求文档、版本及对象 Token |
| 对象 Token 未固定签名用途、下载 URL、可见性 | 定义 object_access Token Schema，与服务 Token 采用不同 token_type/audience；授权及哈希均绑定签名 |
| Worker issuer 与 Java 当前签发行为不一致 | Worker 使用 Java 为具体任务签发的服务 Token，issuer 固定 java-api，不能自行扩权 |
| 阶段 01 统一信封与 Python 专用成功响应不一致 | 成功响应服从优先级更高的 OpenAPI（Ack/Retrieve/Chat），错误统一 request_id/code/message/data |
| 诊断 Header 是否可省略含糊 | 契约固定请求 ID 必填；诊断 tenant/user Header 可省略，提供时必须一致，均不作为授权来源 |
| callbacks 当前无 Java HTTP 实现 | 完成 Python 签发与发送、重试/幂等事件测试；真实 Java 任务状态联调单列未完成，不能伪称通过 |

## 验证顺序

1. 安装并锁定官方组件，验证 Reader/Splitter/Qdrant 集成的实际 API。
2. 用本地 Qdrant 引擎和 Mock Provider 跑通解析、切分、索引、检索与引用。
3. 验证 JWT、跨租户/知识库/可见性、active、重放、对象 SSRF/哈希、幂等冲突。
4. 验证任务重试、回调重试、版本切换、重复删除、SSE、契约与静态检查。
5. 记录本地引擎与真实基础设施、Mock 与真实模型的验收差异。
