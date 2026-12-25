# API 契约

`contracts/openapi` 是 Java 对外 API、Java 与 Python 内部 API 的唯一契约来源。实现代码必须以这里的请求、响应、错误码、状态枚举和安全要求为准；文档中的示例不能替代契约文件。

- `openapi/java-api.yaml`：Java 对外接口和 Python 回调 Java 的内部接口。
- `openapi/python-rag.yaml`：Java 调用 Python RAG 的内部接口。
- 前端阅读入口：[Java 接口与返回数据](../docs/后端接口与返回数据.md)；内部协议说明：[Python 内部接口与返回数据](../docs/Python内部接口与返回数据.md)。Java 已实现操作使用具名 `data` Schema，规划操作标注实现状态；契约存在不表示接口已可用。
- [当前接口同步清单](../docs/接口同步确认清单.md)：从OpenAPI自动生成实现状态、成功Schema与Vue映射；frontend的`npm run contracts:check`检查漂移。
- [frontend/README](../frontend/README.md)、[最新验收记录](../docs/最新验收记录.md)：当前切片、页面边界与实际返回验证。
- [报告格式](../docs/后端验收报告格式.md)：严格报告一致性规则及其局限。
- 所有服务 JWT 都必须校验签发方、受众、签名、有效期、权限范围、租户、用户、请求 ID 和 `jti`。
- 客户端只能提交“请求访问哪些知识库”，不能提交或覆盖授权租户；Java 必须重新计算授权范围。
- Python 文档处理使用 Java 签发的 `object_access_token`，对象 Key 从 Token 获取，不信任客户端传入的任意路径。
- Python 回调 Java 使用 `aud=java-api` 的短期服务 JWT；`event_id` 和 `sequence` 用于幂等和乱序检测。

本目录只固定协议，不负责启动 MySQL、Qdrant、Redis 或 MinIO。
