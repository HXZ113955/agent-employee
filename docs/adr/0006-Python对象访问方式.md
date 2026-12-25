# ADR-0006：Python 访问原始文件的方式

- 状态：Proposed
- 日期：2026-09-29
- 决策人：项目负责人
- 关联：[总体文档 §5.3](../总体文档.md)、[架构评审 §3.6](../archive/架构评审.md)

## 背景

当前约定：Java 签发 `object_access_token`，其中绑定租户、知识库、文档、版本、对象哈希；Python 验证后从 Token 中取出对象 Key，再**用自己的 MinIO 凭证**读取对象。

问题在于，Token 只是“允许读这个 Key”的声明，真正的访问能力来自 Python 自身的 MinIO 凭证，而这份凭证能读取所有租户的对象。解析器一旦被攻破，攻击者可以绕过 Token 直接读取全部原始文件。

## 决策

Java 为每次入库生成 **MinIO 预签名 GET URL**（有效期 ≤ 10 分钟，只针对单个对象），放进签名的 `object_access_token` 内（不作为请求体的自由字段）。Python 不持有原始文件桶的任何凭证。

- Python 下载前校验 URL 的 host 属于配置的 MinIO 地址白名单（防 SSRF），下载后校验内容哈希与 Token 中的 `content_sha256` 一致。
- MVP 不持久化解析中间文件：重试时从原始文件重新解析。确需持久化时，由 Java 签发预签名 PUT URL，写入独立的中间文件桶。
- 预签名 URL 属于敏感信息，不得写入日志。

## 备选方案

### 方案 A：`object_access_token` + Python 自有 MinIO 凭证（现状）

| 维度 | 评估 |
| --- | --- |
| 复杂度 | 低 |
| 爆炸半径 | 大：Python 被攻破 = 所有租户原始文件泄露 |

### 方案 B：A + MinIO 策略限定只读

降低了写入和删除风险，但读取范围仍是全部租户，没有解决核心问题。

### 方案 C：预签名 URL，Python 零凭证（采纳）

| 维度 | 评估 |
| --- | --- |
| 复杂度 | 低：MinIO SDK 原生支持预签名 |
| 爆炸半径 | 小：只能读取当前任务那一个对象，且 10 分钟内有效 |
| 代价 | Python 需要 SSRF 防护；重试时要向 Java 重新获取 URL（Worker 重派时本来就会重新签发） |

## 取舍分析

C 把“授权声明”变成了“访问能力本身”，最小权限原则在存储层真正生效，而实现成本与 A 基本相同。代价是 Python 需要从 URL 下载，引入了 SSRF 面，用 host 白名单加签名 Token 封装即可控制。

## 后果

- 更容易：Python 部署不再需要任何 MinIO 密钥，密钥管理面缩小。
- 更难：没有中间文件缓存，重试时要重新解析（MVP 可以接受）。
- 重新评估：解析成本很高（例如 OCR）、需要缓存中间结果时。

## 行动项

1. [ ] 契约：`object_access_token` 声明中增加 `download_url`、`content_sha256`、`expires_at`。
2. [ ] Java `document`/`rag.client`：生成预签名 URL。
3. [ ] Python：URL host 白名单、哈希校验、日志脱敏。
