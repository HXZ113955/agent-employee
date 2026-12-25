# Vue 知识工作台

Vue 3.5 / TypeScript / Vite 8，当前版本 0.1.0，Java 契约 1.2.1。本期是**已实现 Java 接口的 Vue 功能切片**；全系统阻塞见 [当前实施计划](../docs/实施计划.md)，最新执行结果见 [最新验收记录](../docs/最新验收记录.md)。

## 开发

Node.js >=22.12。先启动 Java API，再启动前端：

```powershell
npm ci
Copy-Item .env.example .env.local
# 在 .env.local 设置 JAVA_API_PROXY_TARGET，默认 http://127.0.0.1:8080
npm run dev
```

默认地址 http://127.0.0.1:5173。浏览器仅请求 Java 公共 API。`JAVA_API_PROXY_TARGET` 为 Vite 服务端变量；`VITE_*` 会公开到浏览器，不能放密钥。生产环境将 `/api/v1` 同源反向代理到 Java，开发代理不包含在 `dist` 中。

## 页面与行为

- 登录：密码/开发短信验证码、可选租户 ID、短信冷却提示、实际错误及请求号。密码账户需要后端预置；开发短信 accepted 不证明实际送达。
- 工作总览：当前租户、真实可见 KB 数量和服务连通状态；不伪造文档数量、使用量或 RAG 质量指标。
- 知识库：实际全量列表、本地名称搜索、创建及可空描述/默认可见范围；没有服务分页、删除或编辑按钮。
- 访问授权：USER/DEPARTMENT/TENANT 列表与添加；对应主体条件正确，后端拒绝显示实际错误；没有撤销/编辑接口。
- 文档上传：PDF/DOCX/MD/TXT、20 MiB、255 Unicode 码点文件名、可选标题、原生 FormData、同一操作重试保留幂等键。202 显示已受理，再使用返回的 `task_id` 查询结果。
- 任务：按 ID 查询，2 秒轮询非终态，终态/离页/退出/手动停止结束轮询，旧序列不覆盖新进度；没有任务列表、失败详情、重试/取消/SSE 等未实现内容。

上传和任务默认由 `VITE_DOCUMENT_TASK_ENABLED=false` 关闭，界面说明需要 MySQL 环境。设为 true 仅开放前端表单，不授予权限、不证明后端开启；当前内存 KB 与 MySQL 授权仍未贯通，不能宣称完整上传链路已通过。

## 对接约定

浏览器只访问同源 `/api/v1/*`，Vite 将开发请求代理到 `JAVA_API_PROXY_TARGET`；生产需同源反向代理。没有浏览器 `/rag/*`、`/internal/*`、MinIO 或供应商调用。

`npm run contracts` 从 Java OpenAPI 生成 TypeScript、运行时响应 Schema 和 [接口映射](../docs/接口同步确认清单.md)。每个响应验证状态、具名字段、必填/可空、枚举、UUID 和 envelope；错误 `data` 必须为 null，HTTP 响应头 `request_id` 与顶层正文相同，204 只接受空正文。上传/任务 `data` 内的 `request_id` 是业务关联 ID，不强行等于本次 HTTP 请求号。

JSON ID 仍为整数；前端只接受 `[1, Number.MAX_SAFE_INTEGER]`，拒绝越界或舍入后整数，等待后端统一字符串大 ID 协议。KB/ACL 保留 camelCase，其他接口保留实际 snake_case，不全局改名。

Token 仅保存在页面内存，刷新后重新登录，退出立即清理租户/KB/ACL/任务。并发 401 读取共用一次刷新，各读取最多重放一次；副作用提交不自动重发，刷新后提示重新确认。网络/契约失败显示脱敏错误，不记录 Token/原始响应；文本使用 Vue 插值而不是 v-html。

## 同步与验收

```powershell
npm run contracts          # 更新类型、响应 Schema、接口文档清单
npm run contracts:check    # 只读漂移检查
npm run build              # 漂移、类型检查和生产构建
npm test                   # 模拟 HTTP 的请求层单测
```

真实 Java 与浏览器测试先准备 JAR（仓库根目录）：

```powershell
Set-Location java-api
.\mvnw.cmd test -q
.\mvnw.cmd package -q -DskipTests
Set-Location ..\frontend
npx playwright install chromium
npm run test:e2e
```

已安装 Chrome 可改用 `$env:E2E_BROWSER_CHANNEL="chrome"`，省去下载。E2E 自动启动 18881/15173 两个隔离进程，端口必须空闲，不复用个人后台服务；验证码及 JWT 密钥均为公开的一次性 fixture，不读取本地密钥。关闭 trace/video/自动失败截图避免凭证进入产物；报告只记录操作、状态、追踪号与是否符合契约，不写响应或 Token。报告默认保存在 `reports/UTC时间批次/`，后续执行不覆盖旧证据；可用 `ACCEPTANCE_RUN_TAG` 指定新的批次名称。

## 验收范围与边界

构建、类型/漂移检查、请求层单测、真实 Java HTTP 和浏览器 E2E 分别记录，不能把模拟响应单测计作真实端到端。Playwright 在隔离端口启动真实 Java dev 进程（18881）及 Vite（15173），使用合成手机号、固定测试验证码、三把不同的一次性 JWT fixture。浏览器测试没有 HTTP route mock；覆盖验证码登录、错误密码、KB 创建、null/混合字段、ACL 添加、文本转义、退出清理、刷新失去会话、未启用能力和移动布局。直接 HTTP 另测刷新/撤销、400/401/404 等返回。

上传 202/任务成功由独立 MySQL 四存储业务报告验证；浏览器不绕过登录注入种子 JWT 来伪称上传主链路通过。公共问答/历史/审计和任务操作/SSE 无实现，未进入可用页面或通过覆盖声明。当前账户/KB 为内存开发适配器；真实密码账户需要后端预置，开发短信登录需 Java dev/test 及明确配置 `AUTH_SMS_FIXED_CODE`，没有真实短信发送。刷新页面需重新登录。

判定：所列页面与返回检查通过，只证明当前切片；全用户流程、真实检索质量、生产安全/多实例和整体前端验收仍未完成。
