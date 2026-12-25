# 企业级多租户知识工作台

当前由 Java API、Python RAG 和 Vue 工作台组成。Java/Python 契约 1.2.1，Vue 0.1.0。当前能力、真实阻塞和下一开发顺序只维护在 [实施计划](./docs/实施计划.md)，本轮实际通过范围只维护在 [最新验收记录](./docs/最新验收记录.md)。

## 模块与运行

| 模块 | 入口 |
| --- | --- |
| Java Spring Boot / JDK21 | [java-api/README](./java-api/README.md)，默认 8080 |
| Python LlamaIndex / FastAPI / Python3.12 / uv | [python-rag/README](./python-rag/README.md)，默认 8000，内部服务 |
| Vue3 / TypeScript / Vite / Node>=22.12 | [frontend/README](./frontend/README.md)，默认 5173 |
| OpenAPI 唯一机器契约 | [contracts](./contracts/README.md) |
| 存储 Docker | [docker-compose.yml](./docker-compose.yml)，隔离测试栈见模块 tests/compose.yml |

Docker 目前运行存储，Java/Python/Vue 仍在宿主机启动，尚无全应用 Docker 启动。复制 `.env.example` 并将变量显式导入进程，Java/Python 不自动读取 `.env`；签名密钥至少 32 字节且用户/服务/回调分别设置，Python 不得得到用户签名密钥。前端只调用 Java 公共接口。

Vue 快速开始（先启动 Java，完整配置见模块 README）：

```powershell
Set-Location frontend
npm ci
npm run dev
```

## 文档

[文档索引](./docs/README.md) · [当前实施计划](./docs/实施计划.md) · [最新验收记录](./docs/最新验收记录.md) · [技术债清单](./docs/技术债清单.md) · [Java 接口说明](./docs/后端接口与返回数据.md) · [生成接口清单](./docs/接口同步确认清单.md)

设计与决策见 [总体文档](./docs/总体文档.md)、[ADR](./docs/adr/README.md)；旧实施流水、历史评审和旧验收在 [历史目录](./docs/archive/README.md)，不作为当前结论。Vue 页面行为、对接约定和验收边界统一在 [frontend/README](./frontend/README.md)。

接口变更先更新 OpenAPI 和实现，再执行 `frontend` 的 `npm run contracts`；`npm run contracts:check` 检查类型、响应 Schema 和接口文档清单。文档链接与契约版本检查由 `python-rag/scripts/check_project_docs.py` 负责。真实检索质量、持久化登录到上传的主链路和规划接口仍未通过，当前页面切片不代表全系统已验收。
