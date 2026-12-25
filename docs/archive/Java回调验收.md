> 历史记录：仅保留当时范围和证据，不代表当前实现。最新状态见[当前实施计划](../实施计划.md)和[最新验收记录](../最新验收记录.md)。

# Java 回调 HTTP 状态机切片验收

验证日期：2026-10-02（America/Los_Angeles）。本轮延续 Python Mock 基座，未启用外部模型。

本文件记录首轮内存回调切片。后续已实现 MySQL 事件/任务仓储和本地文档派发；最新范围与验证结果见 [持久化与业务联调验收](Java持久化与业务联调验收.md)，下文未完成项为首轮历史状态。

## 本轮实现与验证

- 实现 `POST /internal/rag/task-events`，由业务服务校验 Python callback JWT；用户 JWT 不可代替回调身份。
- 仅接收 Java 预先登记的任务，绑定任务中的租户、用户、请求 ID；请求体和 X-Request-Id 必须一致，可选诊断租户/用户 Header 不得冲突。
- 事件序号从 1 连续递增；原事件完全相同的重发返回 204，即使任务已经终结；篡改同 event_id、序号冲突和跳号返回 409。
- 验证 PROCESSING → INDEXING → SUCCESS、RETRYING → PROCESSING 和失败/取消路径；SUCCESS 必须 progress=100；终态禁止新转换。
- 新增 4 项 MockMvc 集成测试，经真实 Spring Security/MVC 链验证上述行为、无凭证/错误 scope/跨租户/用户凭证拒绝和参数校验。
- `java-api/mvnw.cmd test -q` 通过；`uv run pytest tests/test_contract.py -q` 2 项通过；`git diff --check` 通过。

证据：`java-api/src/test/java/com/agentemployee/javaapi/TaskCallbackIntegrationTests.java`，本地 JUnit 报告位于 ignored `java-api/target/surefire-reports/`。

## 验收范围

本轮是单进程内存任务适配器和 MockMvc HTTP 协议验收，不是 Python Worker 向真实 Java 网络监听端口的业务联调。任务仅能由 Java 服务方法登记，尚无文档上传/对象存储/任务派发入口；回调不会创建未知任务。

MySQL 任务/事件持久化、跨实例事务、重启恢复、JWT jti 共享撤销/重放注册表、过期任务对账、授权任务查询、文档版本发布、审计和四存储删除编排仍未实现。事件幂等不能替代共享身份防重放机制。下一切片优先实现持久化任务/事件仓储，再接入文档派发并完成真实 Python→Java HTTP 联调。

阶段 00/01/02/03 均不能据此整体标记完成。原 [Python 验收边界](Python开源接入验收.md) 继续有效，Java 回调 HTTP 状态机从未实现推进至本地内存切片已验证。
