# API 契约

`contracts/openapi` 是 Java 对外 API、Java 与 Python 内部 API 的唯一契约来源。实现代码必须以这里的请求、响应、错误码、状态枚举和安全要求为准；文档中的示例不能替代契约文件。

- `openapi/java-api.yaml`：Java 对外接口和 Python 回调 Java 的内部接口。
- `openapi/python-rag.yaml`：Java 调用 Python RAG 的内部接口。
- 所有服务 JWT 都必须校验签发方、受众、签名、有效期、权限范围、租户、用户、请求 ID 和 `jti`。
- 客户端只能提交“请求访问哪些知识库”，不能提交或覆盖授权租户；Java 必须重新计算授权范围。
- Python 文档处理使用 Java 签发的 `object_access_token`，对象 Key 从 Token 获取，不信任客户端传入的任意路径。
- Python 回调 Java 使用 `aud=java-api` 的短期服务 JWT；`event_id` 和 `sequence` 用于幂等和乱序检测。

本目录只固定协议，不负责启动 MySQL、Qdrant、Redis 或 MinIO。
