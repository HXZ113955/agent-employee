# DeepSeek 接入与实测

实测日期：2026-10-02（America/Los_Angeles）；文档同步：2026-10-05。以下联网报告保留原执行结果，本轮 Vue 验收未重跑供应商调用。最新项目状态见 [最新验收记录](最新验收记录.md)。已按项目负责人给出的官方端点与凭证接入真实 DeepSeek LLM，密钥只保存在被 Git 忽略的 `python-rag/.env.deepseek.local`；本文及报告不包含凭证。

## 当前能力

| 环节 | 实现 |
| --- | --- |
| PDF/DOCX/Markdown/TXT 解析与 Qdrant | 真实执行，沿用已验收的开源组件与授权过滤 |
| Embedding、稀疏编码、Reranker | `mock-char-hash-v1` 的词面 Mock；没有真实语义向量模型 |
| LLM 回答生成 | 显式选用 DeepSeek 后调用真实 `deepseek-flash`，按证据回答并返回引用/原文/用量 |
| 缺证据或权限不足 | 无候选时零模型调用；模型判断事实不足时拒答且清空引用 |
| 默认与数据范围 | 默认 Mock；DeepSeek 仅允许指定的 dev/test 合成租户，业务数据和生产未启用 |

因此目前已有真实模型理解问题并生成回答，但语义检索仍未完成。官方公开 API 中本次未见 Embedding/Reranker 接口；不能因兼容 Chat 协议而假设它提供 `/embeddings`。[DeepSeek API 文档](https://api-docs.deepseek.com/api/list-models/)

## 接入实现

- [LLM Provider](../python-rag/app/llm.py)：使用 LlamaIndex `CustomLLM` 与 `structured_predict`，严格 JSON、thinking disabled、temperature 0、无隐藏重试。
- [配置](../python-rag/app/config.py)：生成 Provider 与检索 Provider 分开；SecretStr、验证异常隐藏原始配置输入、启动错误脱敏、官方 HTTPS 端点、合成租户 allowlist；默认超时 45s、最大输出 1024 tokens、响应上限 128KiB。问题最多 20k 字符、证据最多 50 项，原文总输入上限 65536 字符。
- [Engine.chat](../python-rag/app/engine.py)：先检查批准的合成租户和实际授权检索，再构造临时 E1/E2 证据；模型只选择证据 ID 和原文，应用生成实际 Citation。未知 ID、伪造 quote、额外字段、截断、空响应返回脱敏错误。
- [当前 OpenAPI 1.2.1](../contracts/openapi/python-rag.yaml)：`/rag/chat.provider=deepseek`、`retrieval_provider=mock`，模型调用后带 `llm_model`、`prompt_version`、`usage`；引用可带原文 `quote`。`/rag/retrieve.provider` 继续为 Mock。SSE 是验证完整响应后的 answer/done 事件。

未启用真实 Embedding/BGE-M3、模型迁移或生产数据出口。批准与未核验的数据项见 [ADR-0010](adr/0010-DeepSeek合成测试接入.md)。

## 验证证据

真实模型列表预检返回 HTTP 200，确认凭证与配置型号可用。

[首批真实调用报告](../python-rag/reports/deepseek-acceptance.json)：11/11 案例通过，通过 FastAPI TestClient 的服务 JWT 鉴权路由调用真实 DeepSeek HTTPS 服务；包括中英文事实、私有用户/部门不可见、旧版本、无答案及包含恶意指令的证据。5 个有答案案例、6 个无答案案例；其中 1 个无候选问题不调用模型，其他 10 个实际生成调用。一次合成注入案例通过不代表全面抗注入保证。

[完整 44 案例报告](../python-rag/reports/deepseek-accuracy.json) 沿用之前固定的人工相关性标签、语料和词面检索阈值。分别记录候选是否找齐参考文档、回答/拒答、期望证据原文、引用资源与 API schema；不通过案例保持失败，不按模型输出修改标签。

| 验证 | 本次结果 | 含义 |
| --- | --- | --- |
| 全量 Python 回归（含真实 Redis/Qdrant/MinIO） | 150 passed、1 strict xfail，无基础设施跳过 | 既有旧版本发布竞态仍未解决；见 [XML](../python-rag/reports/deepseek-regression.xml) |
| 全量中的 DeepSeek Provider 与契约项 | 77 passed，其中 Provider 75 项 | 使用模拟 HTTP 响应检验身份、引用、输入上限、配置脱敏与错误处理；[XML](../python-rag/reports/deepseek-provider.xml) 从上述实际全量执行结果提取 |
| 基础案例 | 35/36 达到原定回答检查，另 1 个服务 JWT 被正确返回 401 | 空 KB 范围不构成有效服务身份，未进入质量评测；不放宽鉴权 |
| 语义探针 | 2/8 通过 | 5 个没有检索到完整参考证据，另 1 个返回脱敏 503，无法区分上游故障与不可验证模型响应 |
| 44 案例总结果 | 37 passed、7 未通过 | 其中 1 个为鉴权边界拦截；其余 43 个中 37 个达到自动检查、6 个失败，不能作为整体准确率达标证明 |

完整测试获得 37 个经过验证且带用量的模型响应，合计 31148 tokens；该数量不含无候选拒答、鉴权拦截和不可验证响应，不代表所有 HTTP 尝试次数。报告保留原始失败结果，只补充鉴权边界和调用计数说明。失败案例没有通过修改相关性标签或重跑筛选被消除。

自动回答事实正则只覆盖首批案例；扩展案例通过人工预标注的相关文档与期望引用原文判断。所有成功 HTTP 200 响应通过本次引用权限与响应契约检查，但原文匹配不能证明每一句生成答案都被证据蕴含。

这些是合成样本上的自动事实/拒答/引用/原文检查；独立语义蕴含与整体回答忠实度仍未打分，`generation_faithfulness=null`。真实语义 Embedding 质量未评测，阶段 02 和生产 RAG 仍不能整体标记完成。

## 本地使用

已有凭证无需再写入命令行。验收脚本显式读取忽略文件、使用新的测试服务 JWT 和一次性内存索引，不访问现有业务数据：

```powershell
cd python-rag
uv run python -m scripts.verify_deepseek
uv run python -m scripts.verify_deepseek --all-cases --output reports/deepseek-accuracy.json
```

第二条运行全部 44 个案例，会产生真实模型调用；任何质量项失败返回 1 并保留报告。默认离线测试与 Mock 评测不调用 DeepSeek。

启动内部 RAG API 时还需要通过 shell 注入与 Java 相同的 `JWT_SERVICE_SECRET`，及执行任务所需的既有基础设施/回调配置。模型 API Key 不替代 Java 服务鉴权：

```powershell
uv run python -m scripts.run_deepseek --port 8000
```

该启动器绑定 `127.0.0.1`，显式读取本地配置并预检模型。当前 allowlist 只允许合成租户；已有业务租户不自动外发。供应商数据地域、保留与训练策略的正式评审完成前，不扩大到生产/真实业务正文。
