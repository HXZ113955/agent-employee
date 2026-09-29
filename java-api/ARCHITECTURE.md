# Java API 模块架构

## 1. 架构定位

`java-api` 的目标架构是按业务域组织的模块化单体 Spring Boot 服务。它与 `python-rag` 是两个独立部署单元，通过 REST 和短期服务 JWT 通信。当前仓库仍保留早期技术分层代码，后续按本文件逐步迁移。

- Java 负责租户、用户、认证、权限、知识库元数据、文档元数据、任务、聊天记录和审计。
- Python 负责文档解析、切分、Embedding、Qdrant 检索、重排和 LLM 问答。
- Java 的 `rag.client` 只负责调用 Python、传递已验证的租户授权范围、签发对象访问 Token 和接收任务回调，不实现 RAG 算法。
- 当前 MVP 不因为新增业务包而拆成新的分布式服务；先按业务域形成清晰模块，再根据独立部署、独立扩缩容、数据隔离或故障隔离需求拆服务。

## 2. 目标包结构

```text
com.agentemployee.javaapi
├── common
│   ├── config
│   ├── exception
│   ├── security
│   └── tenant
├── auth
│   ├── controller
│   ├── service
│   ├── model
│   └── mapper
├── tenant
├── knowledgebase
├── document
├── task
├── chat
├── audit
└── rag
    └── client
```

这是“按业务域分包”：每个一级目录表示一个业务边界；复杂业务包内部再按 `controller`、`service`、`model`、`mapper`、`repository`、`client` 和 `dto` 细分。

## 3. 模块职责

| 模块 | 职责 | 不负责 |
| --- | --- | --- |
| `common` | 配置、异常、安全、请求 ID、租户上下文和通用响应 | 具体业务规则 |
| `auth` | 登录、Refresh Token、用户 JWT | 知识库授权决策 |
| `tenant` | 租户、成员、部门、角色和权限范围 | 文档解析 |
| `knowledgebase` | 知识库、ACL 和可访问范围计算 | Qdrant 算法 |
| `document` | 上传校验、文档版本、MinIO 元数据 | 原始文件解析 |
| `task` | 状态机、租约、幂等、重试和回调事件 | Python 内部任务状态 |
| `chat` | 问答入口、授权范围、聊天记录和引用 | 直接实现 Qdrant/LLM |
| `audit` | 审计写入和授权查询 | 修改业务状态 |
| `rag.client` | Python REST 客户端、服务 JWT、对象访问 Token 和回调 DTO | Embedding、检索、重排、Prompt、LLM |

## 4. 依赖规则

```text
controller -> service -> repository/mapper/client
                     -> common
```

- `controller` 只处理协议和参数校验，不直接访问数据库。
- `service` 负责用例编排和权限检查。
- `mapper/repository` 只访问本模块拥有的数据，并显式带租户上下文。
- `rag.client` 只能由 `document`、`task`、`chat` 等经过授权的业务服务调用。
- 模块之间通过服务接口、DTO 或领域事件通信，不直接访问其他模块的 Mapper 或内部实体。
- 新增业务默认新增业务包；只有满足独立部署、独立扩缩容、独立数据所有权或故障隔离条件时，才新建 Spring Boot 服务或 Maven 模块。

## 5. 从当前代码迁移

当前代码中的 `config`、`exception`、`controller`、`model`、`mapper`、`server` 和 `utils` 是早期骨架。迁移到目标结构时：

- `config`、`exception`、请求 ID 和安全边界迁移到 `common`。
- `server` 中的用例按职责迁移到 `auth`、`tenant`、`knowledgebase`、`document`、`task`、`chat` 和 `audit`。
- `model` 和 `mapper` 拆分到对应业务模块。
- Python 调用适配器迁移到 `rag/client`。
- 按一个业务域逐步迁移，不一次性重构整个项目；数据库表、权限边界和 API 契约保持不变。

## 6. 当前认证基石

- `auth` 已提供密码登录、短信验证码登录、用户 JWT、Refresh Token 轮换和退出撤销。
- 用户 JWT 与服务 JWT 使用同一基础签名组件但通过 `token_type`、`aud`、`scope`、短有效期和 `kid` 区分用途；Java 调 Python 时由业务服务按已授权范围签发服务 Token。
- 现阶段用户与 Refresh Token 仓储为内存适配器，用于在 MySQL/Redis 未接入时跑通开发与测试；只保存 BCrypt 密码哈希和 Refresh Token SHA-256 哈希。接入基础设施时应替换为 `app_user`、`auth_session` 与 Redis 实现，Controller 和认证用例接口保持不变。
- 短信发送为本地适配器，不会把验证码写入响应或日志。生产接入短信供应商和 Redis 前，不应把当前内存适配器用于多实例部署。
- 当前切片已由 Java 根据成员关系计算并绑定 `tenant_id`，知识库列表和 ACL 操作在服务层再次检查成员状态与权限；客户端的 `X-Tenant-Id` 只能作为诊断信息，不能改变 Token 租户。
- 当前成员、知识库和 ACL 使用内存适配器验证业务规则；接入 MySQL/Redis 前不得用于多实例或生产部署。
