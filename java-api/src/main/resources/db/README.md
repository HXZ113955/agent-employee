# Java 基础数据库设计

## 业务边界

本目录只保存 Java 服务拥有的 MySQL 元数据迁移。当前基础链路是：

Java 按业务域分包，模块边界和数据拥有者以 `java-api/ARCHITECTURE.md` 为准；不允许 Controller 直接访问数据库。

1. 登录用户通过 `tenant_user` 进入当前租户，角色和权限由 RBAC 表计算。
2. Java 根据 `knowledge_base_acl` 计算用户可访问的知识库范围。
3. 上传时先创建 `document` 和 `document_version`，原始文件写入 MinIO，不写入 MySQL。
4. Java 创建 `task`，Worker 通过租约、心跳和重试调用 Python 的 RAG 接口；任务状态只由 Java 更新。
5. Python 只处理 MinIO 文档并写入 Qdrant。MySQL 不保存向量和完整解析文本。
6. 问答结果以受控字段写入 `chat_log`，授权、失败和删除操作写入 `audit_log`。

所有租户域表都带 `tenant_id`，跨租户引用使用组合外键。数据库约束是防错边界，不能替代 Java 授权、租户拦截器和 Python/Qdrant 的过滤条件。

Java 计算知识库授权后，将 `kb_ids`、`department_ids`、`user_id` 和请求范围写入短期服务 JWT；Python 必须按租户、知识库和可见性再次过滤。文档处理使用 Java 签发的 `object_access_token`，不允许客户端直接指定任意 MinIO Key。

## 表分层与隔离约束

- 全局表：`tenant`、`app_user`、`auth_session`、`permission`。
- 租户成员与权限：`department`、`tenant_user`、`role`、`user_role`、`role_permission`。
- 知识库与文档元数据：`knowledge_base`、`knowledge_base_acl`、`document`、`document_version`。
- 可恢复写入：`task`（幂等键、租约、重试和状态版本）。
- 受控问答与审计：`chat_log`、`chat_log_knowledge_base`、`audit_log`。

`app_user` 是逻辑上的 `user` 表名，避免 SQL 中依赖 MySQL 的 `USER` 语法。角色属于租户，权限字典是全局的；成员、角色、知识库、文档、任务、聊天和审计记录都带 `tenant_id`。

1. 租户域外键使用 `(tenant_id, id)` 或 `(tenant_id, foreign_id)` 组合键，数据库层阻止跨租户关联用户、部门、知识库或文档。
2. `knowledge_base_acl` 只允许租户、部门或用户三种主体范围，并通过组合外键校验主体属于当前租户。
3. 文档版本只保存对象 Key、对象 Key 哈希、内容哈希、MIME、大小和索引版本，不保存原始文件或完整解析文本。对象 Key 由应用生成并满足 `tenant_id/kb_id/doc_id/version/...` 的结构。
4. Qdrant 的向量和全文内容不在 MySQL 中实现；MVP 只保存文档版本和索引状态，任务的 `REINDEX`/`DELETE` 操作负责可重复处理和补偿。
5. `task` 的幂等唯一键为 `(tenant_id, task_type, idempotency_key)`；租约、状态版本和事件回调支持抢占、超时、重试及审计。
6. `audit_log` 没有更新时间字段，应用权限应禁止普通用户更新或删除；敏感内容只允许经过应用层加密或脱敏后的 `metadata_json`。
7. 文档类任务同时保存知识库、文档和可选版本 ID，并使用组合外键阻断跨租户资源关联；通用 `resource_type/resource_id` 只用于显示与审计，不作为授权依据。

## 生命周期与保留

- `tenant.status=DELETING`、`document.status=DELETING` 和 `knowledge_base.status=DELETING` 表示删除编排开始；物理清理由 Java 任务协调 MySQL、MinIO、Qdrant、Redis 和搜索缓存，成功后写入 `DELETED`。
- 当前迁移只落地了 `chat_log.retention_until`，用于按记录计算到期时间；租户级文档、聊天、审计保留策略尚未建模。清理任务必须按租户过滤并写 `audit_log`，不能直接级联删除审计记录。
- 数据库不保存 JWT 签名私钥、刷新 Token、模型 API Key、MinIO 密钥或 Redis 密码；这些只能由环境变量、本地 `.env` 或密钥管理系统注入。

## 当前迁移

- `migration/V1__foundation_schema.sql`：基础租户、用户、Refresh Token 会话、RBAC、知识库、文档、任务、聊天和审计表。
- `migration/V2__task_events_and_dispatch.sql`：持久化回调事件和派发意图；事件/任务/文档版本发布在同一 JDBC 事务中处理，不保存签名 URL 或 Token。
- 接口字段和回调协议以 `contracts/openapi/java-api.yaml`、`contracts/openapi/python-rag.yaml` 为准。
- SQL 不创建数据库。执行迁移前由部署配置选择目标 MySQL 数据库。
- SQL 不启动 MySQL，也不包含 MinIO、Redis、Qdrant 的初始化。

## 有意不纳入的内容

客户、联系人、跟进、问题、分析报告和人工反馈属于后续业务库；索引批次明细、通用 Outbox、计费、独立 Schema 和高可用备份属于后续阶段。V2 仅实现当前文档派发和回调恢复所需状态，不代表完整异步任务能力。

`document_version` 只保存对象 Key、哈希、文件信息和索引状态；`chat_log` 的问题和回答字段由应用层加密后保存，不能把明文敏感内容直接写入日志或数据库。
