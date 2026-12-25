# Java API 模块架构

## 1. 架构定位

`java-api` 采用按业务域组织的模块化单体 Spring Boot 服务。它与 `python-rag` 是两个独立部署单元，通过 REST 和短期服务 JWT 通信。早期技术分层代码已迁移到业务域包；`document`、`task`、`rag.client` 已落地本地 Mock 文档派发与回调切片，`chat`、`audit` 尚未落地。

- Java 负责租户、用户、认证、权限、知识库元数据、文档元数据、任务、聊天记录和审计。
- Python 负责文档解析、切分、Embedding、Qdrant 检索、重排和 LLM 问答。
- Java 的 `rag.client` 只负责调用 Python、传递已验证的租户授权范围、签发对象访问 Token 和接收任务回调，不实现 RAG 算法。
- 当前 MVP 不因为新增业务包而拆成新的分布式服务；先按业务域形成清晰模块，再根据独立部署、独立扩缩容、数据隔离或故障隔离需求拆服务。

## 2. 当前包结构

```text
com.agentemployee.javaapi
├── common
│   ├── config
│   ├── exception
│   └── health
├── auth
│   ├── config
│   ├── controller
│   ├── model
│   ├── security
│   └── service
├── tenant
│   ├── controller
│   ├── model
│   └── service
├── knowledgebase
│   ├── controller
│   ├── model
│   └── service
├── document
│   ├── controller
│   └── service
├── task
│   ├── controller
│   ├── model
│   ├── repository
│   └── service
└── rag
    └── client
```

这是“按业务域分包”：每个一级目录表示一个业务边界；复杂业务包按实际需要再分 `controller`、`service`、`model`、`repository`、`client` 和 `dto`。当前 `repository` 只在 `task` 落地；需要持久化边界时再创建对应包和接口，不预建空包或空 `mapper`。

`chat`、`audit` 是已登记但尚未开始的业务模块，契约和实施计划保留；源码目录在开发时创建，不保留空包占位。

## 3. 模块职责

| 模块 | 职责 | 不负责 |
| --- | --- | --- |
| `common` | 配置、异常、请求 ID、健康检查和通用响应 | 具体业务规则、JWT 认证 |
| `auth` | 登录、Refresh Token、用户 JWT、请求认证与 Spring Security 过滤链 | 知识库授权决策 |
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
- `mapper/repository` 只访问本模块拥有的数据；所有租户域查询（含 JOIN 与子查询）必须在查询条件中显式携带 `tenant_id`，不得依赖客户端传入的 `X-Tenant-Id`。
- `rag.client` 只能由 `document`、`task`、`chat` 等经过授权的业务服务调用。
- JWT 配置、签名校验、请求认证和 Spring Security 过滤链全部归 `auth`；`common` 不依赖 `auth`。
- 模块之间通过服务接口、DTO 或领域事件通信，不直接访问其他模块的 Mapper、仓储或内部实体；其他模块只能通过 `tenant.service.TenantAuthorizationService` 使用租户成员能力。
- 新增业务默认新增业务包；只有满足独立部署、独立扩缩容、独立数据所有权或故障隔离条件时，才新建 Spring Boot 服务或 Maven 模块。

## 5. 模块落地状态

| 模块 | 状态 |
| --- | --- |
| `common` | 已实现：请求 ID、统一响应、异常处理、健康检查 |
| `auth` | 已实现：密码/短信登录、Refresh Token 轮换与撤销、请求认证与安全过滤链（内存适配器） |
| `tenant` | 已实现：成员关系、当前租户（内存适配器）；RBAC 管理待实现 |
| `knowledgebase` | 已实现：创建、可见列表、ACL 授权（内存适配器） |
| `task` | MySQL 事件账本、回调事务、派发租约/重试和授权查询；其他 profile 使用内存回归适配器 |
| `document`、`rag.client` | MySQL 首版元数据、MinIO 写入、Java 签发对象授权和 HTTP 派发（默认关闭，仅 dev/test 验收） |
| `chat`、`audit` | 尚未开始，按实施计划逐个落地 |

新增代码直接放入对应业务包，不再新建 `controller`、`server`、`utils` 等顶层技术分层包。包职责统一维护在本文件，各包只保留实现代码，不再放置仅含一句描述的 `package-info.java`。规划模块只在契约、实施计划和本文件中登记，不保留空包；落地时再创建目录。数据库表、权限边界和 API 契约以迁移脚本和 `contracts/openapi` 为准。

## 6. 当前认证基石

- `auth` 已提供密码登录、短信验证码登录、用户 JWT、Refresh Token 轮换和退出撤销。
- 用户 JWT 与服务 JWT 使用同一基础签名组件但通过 `token_type`、`aud`、`scope`、短有效期和 `kid` 区分用途；Java 调 Python 时由业务服务按已授权范围签发服务 Token。
- 现阶段用户与 Refresh Token 仓储为内存适配器，用于在 MySQL/Redis 未接入时跑通开发与测试；只保存 BCrypt 密码哈希和 Refresh Token SHA-256 哈希。接入基础设施时应替换为 `app_user`、`auth_session` 与 Redis 实现，Controller 和认证用例接口保持不变。
- 短信发送为本地适配器，不会把验证码写入响应或日志。生产接入短信供应商和 Redis 前，不应把当前内存适配器用于多实例部署。
- 当前切片已由 Java 根据成员关系计算并绑定 `tenant_id`，知识库列表和 ACL 操作在服务层再次检查成员状态与权限；客户端的 `X-Tenant-Id` 只能作为诊断信息，不能改变 Token 租户。
- 当前成员、知识库和 ACL 使用内存适配器验证业务规则；接入 MySQL/Redis 前不得用于多实例或生产部署。
