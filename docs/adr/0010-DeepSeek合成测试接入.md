# ADR-0010：DeepSeek 合成测试 LLM 接入

- 状态：Accepted（仅 dev/test 合成语料）；真实业务数据与生产使用未评审
- 日期：2026-10-02（America/Los_Angeles）
- 决策来源：项目负责人明确指定 `https://api.deepseek.com` 并提供调用凭证，授权本次开发接入
- 依据：[总体文档 §5.3、§7](../总体文档.md)、[ADR-0009](0009-Python开源基座与旧实现退役.md)

## 决策与范围

1. 新增独立的 `llm_provider=deepseek`。默认 `llm_provider=mock`，Embedding/Reranker 继续固定词面 Mock，不改变 collection 或向量维度。
2. 使用官方 LlamaIndex Core 0.14.25 的公开 `CustomLLM` 与 `structured_predict` 扩展点、现有 httpx 传输。无新增依赖、未修改上游源码。
3. 唯一允许的模型出口为 `https://api.deepseek.com`，可带官方 `/v1` 前缀。HTTPS、拒绝重定向、不继承环境代理；不允许带 URL 凭据、查询参数或 fragment。
4. 官方当前型号已通过真实 `GET /models` 核实为 `deepseek-flash`、`deepseek-v4-pro`。本次选 `deepseek-flash`，显式关闭 thinking，使用 JSON 输出。说明见 [Chat API](https://api-docs.deepseek.com/api/create-chat-completion/)、[JSON Output](https://api-docs.deepseek.com/guides/json_mode/)。
5. API Key 使用 `SecretStr`，由本地被 Git 忽略的 env 文件显式加载，不写入示例、代码、日志、报告或提交；不把模型凭证当作内部服务 JWT。
6. 配置强制 `APP_ENV=dev/test` 和合成租户 allowlist。当前本地验收租户为 `90000001`、`90000007`、`90000010`；它们只承载本仓合成语料。非 allowlist 的 `/rag/chat` 拒绝外发，生产配置拒绝启用 DeepSeek。
7. 出口正文只包含问题、临时证据编号与授权后片段正文；不发送 JWT、请求/租户/用户身份元数据、MinIO URL、对象路径、源文件名。无检索证据不调用外部服务。
8. 输出经严格 schema、候选证据 ID 和精确原文子串校验。真实引用的文档、租户、页码、来源由应用从实际节点生成；拒答清空引用。非法/截断输出及上游失败不退回模拟事实答案。

## 数据评审记录

| 项目 | 本次判断 |
| --- | --- |
| 数据类别 | 版本化的公开合成测试文档与合成问题；人物/部门/额度均为虚构测试值 |
| 外发范围 | 仅授权后的合成片段和问题；问题及片段也作为不可信数据对待 |
| 网络出口 | 项目负责人指定的 DeepSeek 官方 HTTPS API；禁止自定义目标与重定向 |
| 是否跨境 | 供应商实际处理/存储地域尚未完成正式核验，不作境内/境外保证 |
| 供应商保留/训练策略 | 尚未完成合同/账户条款核验，不宣称“不保留”或“不训练” |
| 脱敏 | 身份、JWT、对象地址、文件名等元数据不外发；本次正文为合成数据，无真实业务正文进入此批准范围 |
| 默认 Provider | 默认 Mock；真实 DeepSeek 必须显式选用和命中合成租户 allowlist |
| 生产与业务语料 | 未批准，配置禁止生产启用；后续须先完成上列未核验项及具体数据脱敏评审 |

该有限批准不能等同于供应商合规、业务语料安全或真实语义检索质量验收。完整性发布竞态和 Java 当前版本兜底也不由本次 LLM 接入解决。
