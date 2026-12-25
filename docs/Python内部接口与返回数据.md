# Python 内部接口与返回数据

更新日期：2026-10-05（America/Los_Angeles）。依据当前 `python-rag/app` 实现和 [Python OpenAPI 1.2.1](../contracts/openapi/python-rag.yaml) 整理。示例均为合成数据，数值仅用于说明结构，不包含凭证，也不代表本轮新增联网验收结果。

## 调用边界与前端开发前提

Python `/rag/*` 是 **Java/Worker 的私有接口**，不是浏览器用户接口。Vue 必须调用经后端验收的 Java 对外 API，由 Java 校验用户、租户、角色和知识库权限，再签发短期服务身份调用 Python。不得向浏览器提供 DeepSeek API Key、服务 JWT 签发密钥、内部 service JWT 或对象授权。

下述契约用于后端联调。Vue已按现有Java公共能力开发，但不会直接调用Python或用内部chat替代尚未实现的Java网关。完整RAG质量与发布竞态仍未通过；当前状态见 [实施计划](./实施计划.md)，本轮证据见 [最新验收记录](./最新验收记录.md)。

| 方法与路径 | scope | 正常响应 | 用途 |
| --- | --- | --- | --- |
| `POST /rag/documents` | `rag:documents` | 202 JSON | 受理单个文档版本处理任务 |
| `POST /rag/reindex` | `rag:reindex` | 202 JSON | UPSERT、REINDEX 或 DELETE 任务 |
| `POST /rag/retrieve` | `rag:retrieve` | 200 JSON | 返回权限过滤后的候选引用 |
| `POST /rag/chat` | `rag:chat` | 200 JSON 或 SSE | 生成回答或返回 Mock 证据展示 |

成功 JSON 使用原始 **snake_case** 字段，没有 `code/message/data` 通用包装。失败 JSON 采用第 7 节的错误对象，Java 对外 API 的包装另见其接口文档。

## 1. 通用请求约定

请求体类型为 `application/json`。每次调用必须携带：

| 请求头 | 规则 |
| --- | --- |
| `Authorization` | `Bearer` 服务 JWT，由 Java 签发；本文不提供可用凭证 |
| `X-Request-Id` | UUID，须与 JWT 的 `sub` 和 `request_id` 完全相同 |
| `Idempotency-Key` | 仅 documents/reindex 必需，长度 16–128 个字符 |
| `X-Tenant-Id`、`X-User-Id` | 可选诊断头；如果提供必须与已验证 JWT 一致，不能指定或覆盖授权身份 |

服务 JWT 要求 HS256、当前或上一版受信 `kid`、`iss=java-api`、`aud=python-rag`、`token_type=service`、有效期不超过 60 秒、有效 `iat/nbf/exp/jti` 和对应 scope。`jti` 防重放；重试调用需要新的服务 JWT。JWT 中的 `tenant_id/user_id/kb_ids/department_ids` 决定授权上下文；空 `kb_ids` 不是有效服务身份。

请求模型拒绝额外字段，使用严格类型；整数不能通过字符串或布尔值替代。不得在正文增加租户、用户、可见范围等授权字段。整个 HTTP 请求体最多 131072 字节；文档正文由对象授权指定的对象存储下载，不通过这四个接口上传。

响应头带 `X-Request-Id`。缺少或非法请求 ID 时，middleware 会生成有效 UUID 作为响应头，但错误正文仍可能是 `unknown` 或原始请求 ID。前端不能对错误正文的请求 ID 强制执行 UUID 校验。

## 2. 文档处理：POST /rag/documents

| 字段 | 类型 | 必填 | 约束 |
| --- | --- | --- | --- |
| `task_id` | integer | 是 | 大于 0，业务任务由 Java 创建 |
| `knowledge_base_id` | integer | 是 | 大于 0，必须位于 JWT 授权范围 |
| `document_id` | integer | 是 | 大于 0 |
| `document_version` | integer | 是 | 大于等于 1 |
| `object_access_token` | string | 是 | 长度 1–16384；由 Java 签发并绑定确切对象、版本和可见范围 |

`object_access_token` 是独立的对象访问授权，不能用模型 API Key 或服务 JWT 替代。下面的字符串只是占位符，不能通过真实鉴权。

授权中的 filename 为 1–255 个 Unicode 码点，不能含 `/`、`\` 或 C0/C1 控制字符；1.2.1 的 ObjectAccessClaims、Python 模型与 Java 上传限制已同步。USER/DEPARTMENT 授权必须提供相应非 null 的正整数 user_id/department_id，机器契约已声明条件必填；由 Java 签名声明证据归属，Python 入库不要求归属用户等于发起用户，实际检索再按调用者授权过滤。非法签名对象授权字段统一按 403 `FORBIDDEN` 返回，不回显 Token。

契约：`DocumentRequest`。

<!-- schema: DocumentRequest -->
```json
{
  "task_id": 1001,
  "knowledge_base_id": 3,
  "document_id": 10,
  "document_version": 2,
  "object_access_token": "SYNTHETIC_OBJECT_TOKEN_PLACEHOLDER"
}
```

HTTP 202，契约：`AckResponse`。

<!-- schema: AckResponse -->
```json
{
  "request_id": "39fe3aa0-4515-47b4-8c23-a22dd9b9cdaf",
  "task_id": 1001,
  "accepted": true
}
```

`accepted=true` 只表示执行请求已受理，不表示解析、索引或业务发布成功。Java 拥有任务事实源，任务状态依靠 Python 回调推进，浏览器应查询 Java 任务接口。

幂等键按租户和用户限定范围。同键、同逻辑内容返回首次 ACK；变更逻辑内容返回 409。相同内容续签对象授权允许重试。幂等键默认从首次受理计算固定 24 小时；执行 inbox/outbox 默认从最后成功保存计算 24 小时，持续保存可能续期。相同幂等键返回的 ACK 正文 `request_id` 来自首次受理，可能与本次响应头不同。

## 3. 重建或删除：POST /rag/reindex

| 字段 | 类型 | 必填 | 约束 |
| --- | --- | --- | --- |
| `task_id` | integer | 是 | 大于 0 |
| `knowledge_base_id` | integer | 是 | 大于 0，须经 JWT 授权 |
| `operation` | string | 是 | `UPSERT`、`REINDEX` 或 `DELETE` |
| `document_id` | integer/null | 条件必填 | 大于 0；UPSERT/REINDEX 必填 |
| `document_version` | integer/null | 条件必填 | 大于等于 1；UPSERT/REINDEX 必填 |
| `object_access_token` | string/null | 条件必填 | 若为字符串，长度 1–16384；UPSERT/REINDEX 必须提供非 null 对象授权，DELETE 可省略/null |
| `embedding_model_version` | string/null | 否 | 最长 128 字符，当前只接受 `mock-char-hash-v1` 或 null/省略 |

UPSERT/REINDEX 会重新解析签名对象，不能用该入口迁移到未配置的真实向量模型或不同维度。DELETE 的 `document_id/document_version` 均可省略：删除范围是当前租户、指定 KB 和所提供的可选文档/版本；省略文档字段会扩大到该 KB 的向量范围。该内部能力不得直接映射为未验收的浏览器删除按钮。

UPSERT/REINDEX 缺少或显式 null 的 document_id/document_version/object_access_token、空 Token 或长度超过 16384，均在请求边界返回脱敏 400 `INVALID_ARGUMENT`，不进入内部转换或受理。合法长度的 Token 仍须通过签名、对象身份和授权校验；长度合法不代表授权有效。

REINDEX 请求，契约：`ReindexRequest`。

<!-- schema: ReindexRequest -->
```json
{
  "task_id": 1002,
  "knowledge_base_id": 3,
  "operation": "REINDEX",
  "document_id": 10,
  "document_version": 2,
  "object_access_token": "SYNTHETIC_OBJECT_TOKEN_PLACEHOLDER",
  "embedding_model_version": "mock-char-hash-v1"
}
```

删除单个文档版本的请求，契约：`ReindexRequest`。

<!-- schema: ReindexRequest -->
```json
{
  "task_id": 1003,
  "knowledge_base_id": 3,
  "operation": "DELETE",
  "document_id": 10,
  "document_version": 2
}
```

两类请求成功均返回 HTTP 202 的 `AckResponse`：

<!-- schema: AckResponse -->
```json
{
  "request_id": "39fe3aa0-4515-47b4-8c23-a22dd9b9cdaf",
  "task_id": 1002,
  "accepted": true
}
```

DELETE 仅证明 Python 向量删除路径；MySQL、MinIO、Redis 和审计的完整业务删除编排不能由此认定完成。

## 4. 检索：POST /rag/retrieve

| 字段 | 类型 | 必填 | 默认与约束 |
| --- | --- | --- | --- |
| `question` | string | 是 | 1–20000 个字符 |
| `top_k` | integer | 否 | 默认 10，范围 1–50 |

契约：`RetrieveRequest`。

<!-- schema: RetrieveRequest -->
```json
{
  "question": "普通出差费用的审批人和单次额度是什么？",
  "top_k": 5
}
```

HTTP 200，契约：`RetrieveResponse`。

<!-- schema: RetrieveResponse -->
```json
{
  "request_id": "39fe3aa0-4515-47b4-8c23-a22dd9b9cdaf",
  "candidates": [
    {
      "tenant_id": 90000001,
      "knowledge_base_id": 3,
      "document_id": 10,
      "document_version": 2,
      "chunk_id": "7a94ec24-b390-5290-9fe7-1cc7ebdbcfd6",
      "page": 1,
      "source": "合成报销制度.txt",
      "score": 0.6,
      "embedding_model_version": "mock-char-hash-v1"
    }
  ],
  "elapsed_ms": 25.0,
  "provider": "mock"
}
```

`candidates` 允许空数组，并可能少于 `top_k`。Qdrant 的密集/稀疏预取与融合查询均限定租户、授权 KB、active 版本及 TENANT/USER/DEPARTMENT 可见范围，所得候选再进行 Mock 重排。返回的 `provider` 始终是检索 Provider，当前为 Mock。

当前候选仅有 Citation 元数据，**没有片段正文、quote、过滤摘要或分阶段候选数**。总耗时 `elapsed_ms` 不能拆解为未实现的解析、召回、重排或模型耗时。

## 5. Citation 字段

契约：`Citation`。`/rag/retrieve.candidates` 与 `/rag/chat.citations` 使用同一结构。

| 字段 | 类型 | 当前返回规则 |
| --- | --- | --- |
| `tenant_id` | integer/int64 | 实际证据租户 |
| `knowledge_base_id` | integer/int64 | 实际证据 KB |
| `document_id` | integer/int64 | 实际证据文档 |
| `document_version` | integer | 实际文档版本 |
| `chunk_id` | string | 实际片段 ID |
| `page` | integer | 大于等于 1；PDF 为物理页序号，TXT/DOCX/Markdown 固定 1 |
| `source` | string | 来源文件名 |
| `score` | number | 当前 Mock 重排分值，不能显示为答案置信度 |
| `embedding_model_version` | string | 当前为 `mock-char-hash-v1` |
| `quote` | string | DeepSeek chat 选中证据时提供非空原文；retrieve 与 Mock chat 不提供 |

当前实现总是返回前九个字段，1.2.1 OpenAPI 已将这些稳定字段全部列为 required；quote 为可选非空字符串，最多 4096 字符，在 DeepSeek 的非空 citations 中必填。字段省略不等于 null。不得把 DOCX/Markdown/TXT 的 page=1 显示为已验证的真实分页定位。

## 6. 问答：POST /rag/chat

请求字段继承 retrieve，额外接受布尔 `stream`，默认 false。契约：`ChatRequest`。

<!-- schema: ChatRequest -->
```json
{
  "question": "普通出差费用的审批人和单次额度是什么？",
  "top_k": 5,
  "stream": false
}
```

### 6.1 DeepSeek 有证据回答

HTTP 200，契约：`ChatResponse`。

<!-- schema: ChatResponse -->
```json
{
  "request_id": "39fe3aa0-4515-47b4-8c23-a22dd9b9cdaf",
  "answer": "普通出差费用由直属经理审批，单次额度为 1800 元。",
  "citations": [
    {
      "tenant_id": 90000001,
      "knowledge_base_id": 3,
      "document_id": 10,
      "document_version": 2,
      "chunk_id": "7a94ec24-b390-5290-9fe7-1cc7ebdbcfd6",
      "page": 1,
      "source": "合成报销制度.txt",
      "score": 0.6,
      "embedding_model_version": "mock-char-hash-v1",
      "quote": "普通出差费用由直属经理审批，单次额度为 1800 元。"
    }
  ],
  "provider": "deepseek",
  "retrieval_provider": "mock",
  "llm_model": "deepseek-flash",
  "prompt_version": "deepseek-grounded-v1",
  "usage": {
    "prompt_tokens": 853,
    "completion_tokens": 58,
    "total_tokens": 911
  },
  "generation_elapsed_ms": 1200.0
}
```

| 字段 | 规则 |
| --- | --- |
| `provider` | 回答 Provider，当前可为 `mock` 或 `deepseek` |
| `retrieval_provider` | 当前固定 `mock`；真实 LLM 不代表真实语义检索已启用 |
| `llm_model` | 成功完成并校验模型响应后提供实际模型名 |
| `prompt_version` | 模型调用使用的证据提示词版本 |
| `usage` | 调用后提供非负整数 `prompt_tokens/completion_tokens/total_tokens`；可能另含缓存计数和 `prompt_tokens_details.cached_tokens` |
| `generation_elapsed_ms` | 模型生成步骤耗时，非整个接口总耗时 |
| `refusal_reason` | 拒答时为 `NO_RELIABLE_EVIDENCE`；有答案时省略 |

模型只选择临时证据 ID 与原文，应用映射实际 Citation；未知证据 ID、伪造原文、截断或不可验证响应不会作为成功答案返回。

DeepSeek 当前另有实现限制：问题加全部证据原文最多 65536 字符，输入证据最多 50 项，验证后的回答最多 8192 字符、单条 quote 最多 4096 字符、选中证据最多 20 项。输入超限返回 400，输出违反模型约束按不可验证响应处理；1.2.1 已在 `x-runtime-limits` 记录输入限制，并在 DeepSeek 响应分支约束回答、引用数与 quote。Mock 的候选/引用上限为 50，不能套用真实生成的 20 项上限。

### 6.2 默认 Mock

有候选时，answer 是固定展示提示，不是事实答案。契约：`ChatResponse`。

<!-- schema: ChatResponse -->
```json
{
  "request_id": "39fe3aa0-4515-47b4-8c23-a22dd9b9cdaf",
  "answer": "Mock 模式：仅展示检索证据，不生成事实回答。",
  "citations": [
    {
      "tenant_id": 90000001,
      "knowledge_base_id": 3,
      "document_id": 10,
      "document_version": 2,
      "chunk_id": "7a94ec24-b390-5290-9fe7-1cc7ebdbcfd6",
      "page": 1,
      "source": "合成报销制度.txt",
      "score": 0.6,
      "embedding_model_version": "mock-char-hash-v1"
    }
  ],
  "provider": "mock",
  "retrieval_provider": "mock"
}
```

### 6.3 无候选或证据不足

无候选时零模型调用。契约：`ChatResponse`。

<!-- schema: ChatResponse -->
```json
{
  "request_id": "39fe3aa0-4515-47b4-8c23-a22dd9b9cdaf",
  "answer": "无法从知识库确认",
  "citations": [],
  "refusal_reason": "NO_RELIABLE_EVIDENCE",
  "provider": "deepseek",
  "retrieval_provider": "mock"
}
```

该响应的 `provider=deepseek` 表示已配置的回答 Provider，不能据此判断发生了外部调用。无候选路径省略 `llm_model/prompt_version/usage/generation_elapsed_ms`，不会返回这些字段为 null。若已经调用模型、模型判定证据不足，则 answer 同样为拒答文字且 citations 为空，但保留上述模型元数据与用量。1.2.1 规定这四个模型字段全部提供或全部省略；ChatResponse 稳定必填 request_id/answer/citations/provider/retrieval_provider，拒答必须为空 citations 并携带 refusal_reason。

默认配置保持 Mock。DeepSeek 只有显式启用、环境为 dev/test 且合成租户位于 allowlist 时可调用；非批准租户返回 403。真实业务正文和生产未启用。Embedding、稀疏编码和 Reranker 仍为 `mock-char-hash-v1`。

### 6.4 SSE 返回

将请求 `stream` 改为 true，正常返回 `Content-Type: text/event-stream`。当前实现先完成检索、生成及完整响应验证，再发送一个 answer 事件和一个 done 事件。没有逐 token 增量、heartbeat、事件 ID 或 `Last-Event-ID` 重放。

以下是无可靠证据时的完整 SSE 示例；answer 的 data 必须符合 `ChatResponse`，done 的 data 为 `{"complete":true}`。OpenAPI 的 `x-sse-events` 已引用具名 `ChatAnswerEvent`/`ChatDoneEvent`，顺序为 answer、done，`x-sse-replay:false`；字符串传输内容在测试中解析后验证这两个事件：

```text
event: answer
data: {"request_id":"39fe3aa0-4515-47b4-8c23-a22dd9b9cdaf","answer":"无法从知识库确认","citations":[],"refusal_reason":"NO_RELIABLE_EVIDENCE","provider":"mock","retrieval_provider":"mock"}

event: done
data: {"complete":true}

```

请求错误和模型失败发生在 SSE 开始之前，返回对应 HTTP 状态及普通 JSON 错误，不发送上述 answer/done。Java 对外代理的 SSE 契约须单独验收。内部 POST 与 Bearer 请求头不直接适配原生 EventSource，未来 Vue 实现应按 Java 的最终契约选择 Fetch 流读取等方式。

## 7. 错误返回

统一契约：`ErrorResponse`，`data` 必须为 null。参数错误不返回原始 input、授权字段或堆栈；供应商原始错误和不可验证输出也不会透传。

以下为 HTTP 503 的合成示例：

<!-- schema: ErrorResponse -->
```json
{
  "request_id": "39fe3aa0-4515-47b4-8c23-a22dd9b9cdaf",
  "code": "TASK_FAILED",
  "message": "DeepSeek generation unavailable or response rejected",
  "data": null
}
```

| HTTP | code | 触发原因与语义 |
| --- | --- | --- |
| 400 | `INVALID_ARGUMENT` | 请求模型校验、幂等键长度、文档授权缺失、未配置 embedding 版本或生成输入超限 |
| 401 | `AUTHENTICATION_FAILED` | 缺少服务 Bearer、JWT 过期/非法、请求 ID 不匹配、非法服务上下文或身份重放 |
| 403 | `FORBIDDEN` | scope/KB 权限不足、对象授权不匹配、租户不在 DeepSeek 合成范围 |
| 409 | `IDEMPOTENCY_CONFLICT` | 相同幂等键逻辑内容改变或任务已被另一次请求保留 |
| 409 | `STATE_CONFLICT` | 文档版本/索引状态或执行租约冲突 |
| 413 | `INVALID_ARGUMENT` | HTTP 请求体超过 128 KiB |
| 422 | `TASK_FAILED` | 文档解析失败、超限或没有可用正文；通常在异步执行路径形成任务失败，不表示每次都由受理接口同步返回 |
| 503 | `TASK_FAILED` | 执行存储不可用、模型不可用/响应被拒绝或未捕获服务异常 |
| 504 | `UPSTREAM_TIMEOUT` | DeepSeek 请求超时 |

模型默认超时 45 秒、最大输出 1024 tokens、响应上限 128 KiB，无隐藏重试。HTTP 503 不能当成缺证据拒答；只有 HTTP 200 配合 `NO_RELIABLE_EVIDENCE` 才是明确的拒答响应。异步执行失败应通过 Java 任务查询和事件语义呈现。

## 8. 契约差异与后端验收门禁

当前请求模型的字段、必填及基本限制与 OpenAPI 对应。以下范围必须保留在验收报告和 Vue 开发条件中：

1. **完整 RAG 质量门禁未通过。** [DeepSeek 全量报告](../python-rag/reports/deepseek-accuracy.json) 共 44 例，37 passed、7 未通过；其中 gate-12 是正确的鉴权 401，未进入质量评测。43 个质量案例中 37 通过、6 失败；probe-01/03/04/05/07 未检索到完整参考证据，probe-06 返回脱敏 503。`semantic_embedding_quality` 和 `generation_faithfulness` 均为 null，不能将合成自动检查称为完整真实 RAG 准确性通过。
2. **发布竞态尚未解决。** [既有全量 Python 回归](../python-rag/reports/deepseek-regression.xml) 为 150 passed、1 strict xfail。`test_stale_inflight_activation_cannot_republish_an_older_version` 复现失租旧 Worker 的在途 Qdrant 激活请求迟到，可能使旧新版同时 active。Redis 任务写入 fencing 不等于跨存储原子发布。
3. **真实语义检索未接入。** 当前配置只接受 Mock Embedding/Reranker；模型/维度迁移到新 collection 需要显式实现及验收，不能仅修改返回的 provider 标签。
4. **retrieve 内容与观测未补齐。** 尚无片段正文、过滤摘要、分阶段候选数和 embedding 生成时间。标题/段落定位、结构化表格/代码/列表策略与 OCR 也未完成；这些字段不能预先写成现有返回。
5. **已有响应契约已收紧，完整业务映射仍待完成。** 1.2.1 已固定 ACK、retrieve、chat、Citation 的稳定字段、模型元数据组合、拒答及 DeepSeek 引用边界；health/metrics 和 SSE 也有可验证返回定义。实际 Mock/拒答/非空证据/SSE 与异常响应进入契约回归；这些检查不替代全部真实模型、Java 对外转换或存储业务验收。
6. **Java 对外链路仍需独立验收。** Java 拥有业务任务及权限事实源；对外 chat/retrieve、返回 DTO、取消/重试和错误映射必须经实现与验收后才能绑定 Vue。认证/RBAC/KB 适配器、回调共享身份防重放、过期恢复/对账、审计和四存储删除等边界见 [当前实施计划](实施计划.md)；已有四存储业务及 Vue 切片证据见 [最新验收记录](最新验收记录.md)。
7. **生产范围不能由本机合成测试证明。** mTLS、存储加密、保留调度、解析沙箱、容量/高可用及真实业务数据出口仍需单独验收。`/health` 的 UP 仅表示进程可响应，不能证明依赖或模型就绪。

本文件是当前接口事实说明，不会解除上述门禁。供应商与质量的历史证据参见 [DeepSeek 接入与实测](DeepSeek接入与实测.md) 与 [原始 Python 完整性与 RAG 准确性验收](archive/Python完整性与RAG准确性验收.md)。

## 9. 运维接口与持续同步覆盖

`GET /health` 公开返回原始字段 `status:"UP"`、`provider:"mock"`、`retrieval_provider:"mock"` 及配置的 `llm_provider`（mock/deepseek），没有 Java envelope；OpenAPI 使用 `HealthResponse`。`GET /metrics` 需 `rag:metrics` 服务 scope，返回 `text/plain` Prometheus 文本，未认证为 401，缺少 scope 为 403，错误使用 ErrorResponse。两者都不供 Vue 作为业务接口调用。

24h 是可配置 `task_ttl_seconds` 的默认值：幂等记录从首次受理计时，inbox/outbox 从每次成功保存续期。1.2.1 同步了此语义、`X-Request-Id` 响应头和可选诊断身份头。诊断头只能与已验证 JWT 的身份一致，不能改变授权。ACK 正文可沿用第一次请求的 request_id，本次响应头是本次 HTTP 的追踪 ID。

`sync_contract.py` 现在同步请求模型、具名响应、对象条件、SSE 和响应头；`--check` 只读检查，无差异退出 0，漂移退出 1 且不写文件。契约回归比较完整规范化请求结构，并验证实际 ACK、非空 Citation、Mock、拒答、health、metrics 和解析后的 SSE，另覆盖缺稳定字段、部分模型元数据及非法引用的拒绝分支。模拟模型响应的验证不代表新增联网模型验收。

CI 已加入契约无漂移检查，并在 RUN_LIVE_INFRA=1 下专门执行 roundtrip、Redis fencing 和 Qdrant immutable replay 三项 live 测试，随后拒绝 skipped/xfail/失败报告。离线步骤仍保留已知发布竞态 xfail，Mock 质量步骤仍主要执行安全/引用结构检查，因此 CI 绿色不能证明完整后端或真实 RAG 质量全部通过。只读严格报告检查的格式见 [后端验收报告格式](后端验收报告格式.md)，本轮证据见 [最新验收记录](最新验收记录.md)，10月3日证据保留在 [历史接口验收](archive/后端接口一致性开发验收.md)。
