> 历史记录：仅保留当时范围和证据，不代表当前实现。最新状态见[当前实施计划](../实施计划.md)和[最新验收记录](../最新验收记录.md)。

# Java 持久化与文档业务 HTTP 联调验收

验证日期：2026-10-02（America/Los_Angeles）。当前结果：本地 Mock 文档链路验收通过；真实进程/HTTP/四存储的 7 组检查全部通过。阶段整体与生产验收仍未完成。

## 验证结果与证据

| 验收项 | 结果与范围 |
| --- | --- |
| Java 回归 | 21 项通过，0 失败；含 4 项回调 HTTP、2 项派发 ACK/小 ID 幂等键协议测试 |
| Python 回归 | 36 项通过，0 跳过；35 项离线与 1 项真实 Redis/Qdrant/MinIO 测试 |
| Ruff / 格式化 / MyPy / 契约 | 通过；MyPy 检查 11 个应用模块，两份 OpenAPI 契约检查通过 |
| 上传幂等与持久化授权 | 相同内容返回原任务，改动内容 409；缺权限 403、跨租户资源 404 |
| 回调事务与并发 | 临时 CHECK 约束制造任务更新失败，事件插入与状态全部回滚；4 个并发重复回调只留 1 条事件；跳号 409 |
| Java 重启恢复派发 | Python 不可用时任务仍为 PENDING；Java 重启后从持久化意图重新派发，202 只将派发标为 SENT |
| Python 重启恢复回调 | Java 不可用时成功索引并保留 3 个未投递事件；Python 被中止后等待原租约过期，同一加密密钥恢复 inbox/outbox 并补投递 |
| Java 重启后事件幂等 | 已投递的 3 个原事件重发均 204，账本仍为 3 条；改动事件 409、伪造租户/请求 ID 401 |
| 文档版本发布 | 回调成功后事务提交文档 ACTIVE、首版 current_version_no=1、parser/index READY |
| 真实向量隔离 | Java 签发 USER 可见对象授权，经 Python 入库后上传者可检索；其他租户与同租户其他用户返回空 |
| 旧用户 Token 撤销边界 | 暂停持久化成员后，暂停前签发的用户 Token 无法继续查询或上传，均 403 |

证据：[7 组业务联调报告](../../python-rag/reports/java-business-acceptance.json)、[36 项 Python JUnit](../../python-rag/reports/final.xml)。Java JUnit 报告存于 ignored `java-api/target/surefire-reports/`。测试脚本和 CI 步骤可重复执行，未测试登录持久化或外部模型。

## 实现范围

- 增加 Flyway V2：任务事件账本、连续事件序号、派发状态/租约/重试时间及请求内容哈希；V1 不改动。
- 补齐 Spring Boot 4 Flyway starter，使 MySQL profile 启动实际校验并执行迁移；此前仅有 Flyway Core 依赖未启用自动迁移。
- MySQL profile 使用 JDBC 任务仓储，行锁串行化并发回调。事件插入、任务状态/序号和文档版本状态发布共享事务，失败回滚；非 MySQL profile 保留内存回归适配器。
- 实现 `POST /api/v1/documents` 和 `GET /api/v1/tasks/{taskId}`。每次请求重新校验持久化活动租户/用户/成员、RBAC 权限和 KB 授权，查询限定当前租户和任务创建者。
- 上传只接受 PDF/DOCX/Markdown/TXT，最多 20 MiB；创建文档、首版元数据、任务和派发意图后，Java 使用官方 MinIO Java SDK 写入对象。原始文件、服务 JWT、对象授权和预签名 URL 不写入 MySQL。
- 对象写入完成前派发状态为 NONE；相同幂等键/内容的重试可以补完中断上传。完成后转 PENDING，由租约派发器签发新的短期服务 JWT 和对象授权，通过真实 HTTP 调用 Python。收到 202 只标记派发成功，业务任务状态由回调推进。
- 默认上传片段为 USER 可见，仅上传者可检索；本轮不提供文档可见性编辑、已有文档版本替换或索引模型迁移。
- Python 中途处理恢复先发 RETRYING 再发 PROCESSING，防止 Java 收到非法 INDEXING → PROCESSING 转换。

## 可复现验收

```powershell
docker compose -p agentemployee-java-acceptance -f java-api/tests/compose.yml up -d --wait
docker compose -p agentemployee-pytest -f python-rag/tests/compose.yml up --build -d
cd java-api
./mvnw.cmd package -q
cd ../python-rag
uv sync --frozen
uv run python -m scripts.wait_infra
uv run python -m scripts.accept_java_business
```

脚本固定连接独立 MySQL `127.0.0.1:13306/acceptance`、Redis 16379 DB 14、Qdrant 16333 和 MinIO 19000，不接收业务数据库或凭证。Java/Python 使用随机本地端口与独立真实进程。验收后仅清理当前随机租户、bucket、collection 和合成用户；不 flush Redis，不清空业务数据库。

Windows 中止 Python 进程会留下 150 秒 KB 租约，脚本等待真实租约过期，再验证回调 outbox 补投递；不通过手动删租约伪造恢复。

输出：`python-rag/reports/java-business-acceptance.json`。进程诊断日志仅存 ignored `java-api/target/business-acceptance/`。CI 已加入同一真实业务验收步骤。

## 当前验收边界

1. 用户及 RBAC/KB 数据由脚本合成，用户 Bearer JWT 为测试夹具；本轮不是登录/Refresh Token/SMS 的持久化验收。既有认证、成员管理与 KB 管理 API 仍使用内存适配器，本轮持久化授权仅覆盖新文档/任务接口。
2. 文档上传默认关闭；只有 mysql 加 dev/test、`DOCUMENT_INGEST_ENABLED=true` 才可启用。病毒扫描、内容嗅探、配额和生产解析隔离尚未完成，不将该入口开放为生产上传能力。
3. 测试覆盖单任务派发重试、Java/Python 进程中断恢复和回调事件事务，不证明生产多实例高可用或数据库故障切换。上传中断后客户端仍需用相同幂等键重新上传；未实现无人值守对象对账。
4. Java 回调共享 jti 撤销/重放注册表、任务超时对账、24h inbox 过期恢复、无限派发失败处置及审计仍待补齐。事件幂等不能替代身份防重放。
5. 本轮清理是合成验收资源清理，不是业务四存储删除编排。真实模型质量、mTLS、存储加密、保留调度和容量/高可用边界继续沿用 Python 验收报告。

阶段 00/01/02/03 仍未整体完成。下一步优先补齐 Java 回调共享身份防重放和过期任务恢复/对账，再推进认证/权限事实源统一与业务删除编排。
