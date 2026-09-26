# Java 基础数据库设计

## 业务边界

本目录只保存 Java 服务拥有的 MySQL 元数据迁移。当前基础链路是：

Java 目标按业务域分包，模块边界和数据拥有者以 `java-api/ARCHITECTURE.md` 为准；当前旧 `mapper/server` 分层按业务域逐步迁移，不允许 Controller 直接访问数据库。

1. 登录用户通过 `tenant_user` 进入当前租户，角色和权限由 RBAC 表计算。
2. Java 根据 `knowledge_base_acl` 计算用户可访问的知识库范围。
3. 上传时先创建 `document` 和 `document_version`，原始文件写入 MinIO，不写入 MySQL。
4. Java 创建 `task`，Worker 通过租约、心跳和重试调用 Python 的 RAG 接口；任务状态只由 Java 更新。
5. Python 只处理 MinIO 文档并写入 Qdrant。MySQL 不保存向量和完整解析文本。
6. 问答结果以受控字段写入 `chat_log`，授权、失败和删除操作写入 `audit_log`。

所有租户域表都带 `tenant_id`，跨租户引用使用组合外键。数据库约束是防错边界，不能替代 Java 授权、租户拦截器和 Python/Qdrant 的过滤条件。

Java 计算知识库授权后，将 `kb_ids`、`department_ids`、`user_id` 和请求范围写入短期服务 JWT；Python 必须按租户、知识库和可见性再次过滤。文档处理使用 Java 签发的 `object_access_token`，不允许客户端直接指定任意 MinIO Key。

## 当前迁移

- `migration/V1__foundation_schema.sql`：基础租户、用户、Refresh Token 会话、RBAC、知识库、文档、任务、聊天和审计表。
- 接口字段和回调协议以 `contracts/openapi/java-api.yaml`、`contracts/openapi/python-rag.yaml` 为准。
- SQL 不创建数据库。执行迁移前由部署配置选择目标 MySQL 数据库。
- SQL 不启动 MySQL，也不包含 MinIO、Redis、Qdrant 的初始化。

## 有意不纳入的内容

客户、联系人、跟进、问题、分析报告和人工反馈属于后续业务库；索引批次明细、任务尝试事件、Outbox、计费、独立 Schema 和高可用备份属于后续阶段，本次不提前建表。

`document_version` 只保存对象 Key、哈希、文件信息和索引状态；`chat_log` 的问题和回答字段由应用层加密后保存，不能把明文敏感内容直接写入日志或数据库。
