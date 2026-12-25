# Python RAG（LlamaIndex 开源基座）

基于 LlamaIndex Core 0.14.25、官方 File Readers 0.7.0、Qdrant VectorStore 0.10.3。开源来源、许可证和扩展边界见 [THIRD_PARTY](THIRD_PARTY.md)，开发前分析见 [Python 开源接入分析](../docs/archive/Python开源接入分析.md)。旧代码保留在 Git 忽略的备份目录，不参与运行、测试或构建。

## 已实现

- PDF/DOCX/Markdown/TXT 解析（官方 Reader，TXT 使用 Document）、SentenceSplitter、稳定 UUID chunk、幂等 Qdrant upsert。
- dense/sparse 同集合，Qdrant 服务端 RRF；官方 Retriever 强制租户、授权 KB、TENANT/DEPARTMENT/USER 和 active 过滤。
- 先写 inactive、验证数量、关旧版、开新版；旧版本拒绝覆盖新版本；先撤回再删除，重复删除安全。删除同时撤销此前排队的目标 KB/文档执行，防止迟到任务重新发布。
- Java 服务 JWT 当前/上一版密钥、请求 ID、scope、生命周期、租户和诊断 Header 校验；Redis 防重放/撤销。
- 签名对象授权、MinIO origin/对象路径白名单、拒绝跳转、SHA256/文件大小/解析时长/页数限制。Python 零 MinIO 凭证。
- Redis 加密执行 inbox、原子幂等、KB 级租约与续约、所有者/快照 CAS；Worker 重试；outbox 保留 event_id/sequence，使用新 callback JWT 重发。
- `/rag/documents`、`/rag/reindex`、`/rag/retrieve`、`/rag/chat`（JSON/SSE），受保护的 Prometheus 指标。

**默认 Provider 为离线 Mock**：sklearn 词面哈希向量与重排，LlamaIndex MockLLM/ResponseSynthesizer 验证组件链路。问答明确展示“Mock 模式”并返回引用，无证据拒答；不把模拟输出包装成事实答案。

**真实 DeepSeek LLM 已接入**，仅对显式配置的 dev/test 合成租户启用。真实调用能基于授权证据生成回答、选择实际引用并返回原文/模型/用量；Embedding/Reranker 仍为词面 Mock，BGE-M3 未启用。密钥从被忽略的本地 env 文件读取，生产使用尚未批准。启动与真实测试见 [DeepSeek 接入与实测](../docs/DeepSeek接入与实测.md)。

## 启动

使用 CPython 3.12，通过 uv 创建虚拟环境并锁定依赖：

```powershell
cd python-rag
uv sync --frozen
```

从根 `.env.example` 中选取 Python 所需变量，通过当前 shell 注入（不自动加载根 `.env`）。`JWT_SERVICE_SECRET` 与 Java 相同，`JWT_CALLBACK_SECRET` 与 Java 相同且与服务密钥不同；不要将 `JWT_USER_SECRET` 提供给 Python。Redis inbox 需要稳定的 `EXECUTION_ENCRYPTION_KEY`，重启时不能重新生成。

```powershell
uv run uvicorn app.main:app_factory --factory --host 127.0.0.1 --port 8000
```

开发 `WORKER_ENABLED=true` 才会自动消费任务；测试默认显式调用 Worker。没有 Qdrant URL 时仅 dev/test 可以使用进程内 Qdrant，本地重启不保留内存索引。部署配置强制 Redis、远程 Qdrant、双向密钥、稳定加密密钥、Worker 和对象/回调 TLS。

原始对象由 Java 写入 MinIO，并签发 `aud=object-storage`、`token_type=object_access` 的短时 Token。完整声明见唯一事实源 [OpenAPI](../contracts/openapi/python-rag.yaml)。Java 已补齐 MySQL 文档首版/任务/回调事务与本地 Mock 派发入口，见 [业务联调验收](../docs/archive/Java持久化与业务联调验收.md)。Java 不可用时 Python 保留待投递事件；202 只表示受理，业务成功必须由 Java 校验回调后确认。

## 验证

```powershell
uv run ruff check app tests scripts
uv run ruff format --check app tests scripts
uv run mypy app
uv run pytest -q --junitxml=reports/offline.xml
uv run python -m scripts.evaluate_mock
uv run python -m scripts.evaluate_accuracy
uv run python -m scripts.evaluate_accuracy --require-quality-gates
```

DeepSeek 合成联网验收需本地凭证配置，会调用真实模型；普通离线测试不调用外部服务：

```powershell
uv run python -m scripts.verify_deepseek
uv run python -m scripts.verify_deepseek --all-cases --output reports/deepseek-accuracy.json
```

新增 20 条文档记录、44 案例的准确性评测：[完整性与准确性验收](../docs/archive/Python完整性与RAG准确性验收.md)。默认 Mock 生成评测的无答案误接受率 80%，总体引用资源精度 30.34%，`quality_status=failed`；显式 DeepSeek 的联网结果另见 [接入实测](../docs/DeepSeek接入与实测.md)，仍不表示真实语义检索达标。默认评测退出 0 只表示报告生成及安全/引用结构通过；严格命令本次返回 1。旧四例通过不代表 RAG 质量验收。

真实基础设施使用独立测试端口，不接触业务数据：

```powershell
docker compose -p agentemployee-pytest -f tests/compose.yml up --build -d
uv run python -m scripts.wait_infra
$env:RUN_LIVE_INFRA = "1"
uv run pytest tests/test_live_infrastructure.py -q --junitxml=reports/live.xml
docker compose -p agentemployee-pytest -f tests/compose.yml down
```

MinIO 从固定官方源码 RELEASE.2025-09-07T16-13-09Z 构建；源码发布 tag 不能假定存在同名公共容器镜像。Docker 构建和下载需要访问镜像仓库、GitHub 和 Go modules。

## 运行与安全限制

- Java 保留任务事实源；Python inbox 只保存执行上下文与回调投递状态，自最后成功保存起 TTL 24 小时；幂等键从受理起固定 24 小时。任务失败由 Java 重新签发对象授权并派发新任务。
- 回调失败重试原 event_id/sequence，Token 每次重新签发；持续重试会续期执行记录。记录真正过期后的恢复/对账由 Java 负责。
- Redis CAS 防止旧 Worker 覆写任务记录，但不能取消已经发往 Qdrant 的旧请求；跨存储发布 fencing 尚未实现，严格 xfail 覆盖失租时可能双 active 的时序。同版本内容、来源与 ACL 不允许改变，单独 UPDATE_VISIBILITY 仍待实现。
- 模型版本固定为 mock-char-hash-v1；跨模型/维度的 collection 切换需要显式编排和评测。
- 不保存聊天内容。Redis 执行上下文应用层加密；MinIO/Qdrant 的传输、存储加密与保留策略由部署和 Java 管理。
- 解析在独立子进程执行；Linux 设置 CPU/地址空间上限，Windows 本地仅有大小、页数、解压大小和墙钟时间限制。生产需容器内存/CPU 限额与网络隔离。
- mTLS、生产 Java 任务恢复/对账、真实语义检索质量和完整租户四存储删除属于后续验收，不能由本轮离线、本地 HTTP 联调或有限 DeepSeek 合成生成结果推断。

历史验证详情见 [原始验收报告](../docs/archive/Python开源接入验收.md)。本轮接口和真实存储结果统一见 [最新验收记录](../docs/最新验收记录.md)，Vue 仅对接 Java 公共接口，参见 [前端说明](../frontend/README.md)。

当前契约版本为 1.2.1；2026-10-03 的边界、响应/SSE、CI 及真实存储结果保留在 [历史接口验收](../docs/archive/后端接口一致性开发验收.md)。持续同步只读检查：

```powershell
uv run python -m scripts.sync_contract --check
uv run python -m scripts.check_acceptance_report --junit reports/live.xml --require-no-skips --require-no-xfail
```

检查器拒绝必测跳过、xfail、失败及损坏/不自洽报告；只检查已提供报告，不自动证明完整后端通过。真实质量组合的格式见 [验收报告格式](../docs/后端验收报告格式.md)。真实 Java/Python 业务脚本支持 `--output reports/独立报告名.json`，保留历史报告；它使用种子身份、绕过尚未持久化的真实登录，不能作为 Vue 主链路准入证明。
