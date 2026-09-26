# 数据库设计（基础契约）

> 当前 Java 服务的规范迁移入口为 `java-api/src/main/resources/db/migration/V1__foundation_schema.sql`；本目录中的文件保留作已有工作区资料，不作为本次基础迁移的执行入口。

本目录实现文档 0、文档 1 以及阶段 03 所要求的 MySQL 元数据边界。初始迁移为 `migrations/V1__foundation_schema.sql`，目标版本是 MySQL 8.0+，推荐 8.4 LTS，字符集为 `utf8mb4`。

## 表分层

- 全局表：`tenant`、`app_user`、`auth_session`、`permission`。
- 租户成员与权限：`department`、`tenant_user`、`role`、`user_role`、`role_permission`。
- 知识库与文档元数据：`knowledge_base`、`knowledge_base_acl`、`document`、`document_version`。
- 可恢复写入：`task`（幂等键、租约、重试和状态版本）。
- 受控问答与审计：`chat_log`、`chat_log_knowledge_base`、`audit_log`。

`app_user` 是逻辑上的 `user` 表名，避免在 SQL 中依赖 MySQL 的 `USER` 语法。角色属于租户，权限字典是全局的；所有成员、角色、知识库、文档、任务、聊天和审计记录都带 `tenant_id`。

## 隔离约束

1. 租户域外键使用 `(tenant_id, id)` 或 `(tenant_id, foreign_id)` 组合键，数据库层阻止把一个租户的用户、部门、知识库或文档挂到另一个租户。
2. `knowledge_base_acl` 只允许租户、部门或用户三种主体范围，并通过组合外键校验主体属于当前租户。
3. 文档版本只保存 MinIO `object_key`、对象 Key 哈希、内容哈希、MIME、大小和索引版本，不保存原始文件或完整解析文本。对象 Key 必须由应用生成并满足 `tenant_id/kb_id/doc_id/version/...`；使用 SHA-256 唯一索引避免 `utf8mb4` 长索引超限。
4. Qdrant 的向量和全文内容不在 MySQL 中实现；MVP 只保存文档版本和索引状态，任务的 `REINDEX`/`DELETE` 操作负责可重复处理和补偿。
5. `task` 的幂等唯一键为 `(tenant_id, task_type, idempotency_key)`；租约、状态版本和事件回调支持抢占、超时、重试及审计。
6. `audit_log` 没有更新时间字段，应用权限应禁止普通用户更新或删除；敏感内容只允许经过应用层加密或脱敏后的 `metadata_json`。
7. 文档类任务同时保存知识库、文档和可选版本 ID，并使用组合外键阻断跨租户资源关联；通用 `resource_type/resource_id` 只用于显示与审计，不作为授权依据。

## 生命周期与保留

- `tenant.status=DELETING`、`document.status=DELETING` 和 `knowledge_base.status=DELETING` 表示删除编排开始；物理清理由 Java 任务协调 MySQL、MinIO、Qdrant、Redis 和搜索缓存，成功后写入 `DELETED`。
- `tenant` 上的文档、聊天、审计保留天数是默认策略；`chat_log.retention_until` 支持按记录计算到期时间。清理任务必须按租户过滤并写 `audit_log`，不能直接级联删除审计记录。
- 数据库不保存 JWT 签名私钥、刷新 Token、模型 API Key、MinIO 密钥或 Redis 密码。它们必须由环境变量、`.env`（仅本地）或密钥管理系统注入。

## 使用约束

- 迁移工具（Flyway、Liquibase 或等效工具）负责执行版本文件；迁移连接必须预先选择应用数据库。
- 应用查询仍必须显式携带租户上下文；数据库组合外键是防错边界，不替代 Java 授权、MyBatis 租户插件或 Python/Qdrant 过滤。
- 任何新增租户域表必须包含 `tenant_id`、创建/更新时间、组合索引和跨租户外键检查，并补充跨租户、重复幂等、失败恢复和删除清理测试。
