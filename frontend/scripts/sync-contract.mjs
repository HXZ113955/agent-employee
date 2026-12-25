import { readFile, writeFile, mkdir } from 'node:fs/promises'
import { fileURLToPath } from 'node:url'
import { dirname, resolve } from 'node:path'
import YAML from 'yaml'
import openapiTS, { astToString } from 'openapi-typescript'

const directory = resolve(dirname(fileURLToPath(import.meta.url)), '..')
const source = await readFile(resolve(directory, '../contracts/openapi/java-api.yaml'), 'utf8')
const spec = YAML.parse(source)
const operations = {}
for (const [path, item] of Object.entries(spec.paths)) {
    if (!path.startsWith('/api/v1/')) continue
    for (const [method, operation] of Object.entries(item)) {
        if (operation['x-implementation-status'] !== 'implemented') continue
        operations[operation.operationId] = {
            method: method.toUpperCase(),
            path,
            responses: operation.responses,
        }
    }
}
const runtime = { version: spec.info.version, components: spec.components, operations }
const types =
    '/* Generated from Java OpenAPI. Run npm run contracts; do not edit. */\n' +
    astToString(await openapiTS(spec))
const outputs = new Map([
    ['src/api/generated.ts', types],
    ['src/api/contract.json', JSON.stringify(runtime, null, 2) + '\n'],
])
const pages = {
    login: '密码登录',
    refreshToken: '统一请求层',
    sendSmsCode: '验证码登录',
    smsLogin: '验证码登录',
    logout: '退出登录',
    currentTenant: '工作总览',
    listKnowledgeBases: '知识库列表',
    createKnowledgeBase: '知识库创建',
    listKnowledgeBaseAcl: '访问授权列表',
    grantKnowledgeBaseAcl: '添加访问授权',
    uploadDocument: '文档上传（环境开关）',
    getTask: '任务轮询（环境开关）',
    health: '服务连通状态',
}
const rows = []
const publicCount = Object.keys(operations).length
let implemented = 0,
    planned = 0
for (const [path, item] of Object.entries(spec.paths)) {
    for (const [method, operation] of Object.entries(item)) {
        if (!operation.operationId) continue
        const available = operation['x-implementation-status'] === 'implemented'
        if (available) implemented++
        else planned++
        const schema =
            Object.values(operation.responses)
                .flatMap((response) => Object.values(response.content || {}))
                .map((media) => media.schema?.$ref?.split('/').at(-1))
                .find(Boolean) || '204 空正文 / 规划流'
        rows.push(
            `| \`${method.toUpperCase()} ${path}\` | ${available ? '已实现' : '规划'} | ${schema} | ${pages[operation.operationId] || (path.startsWith('/internal') ? '内部回调，浏览器不调用' : '不提供可用页面')} |`,
        )
    }
}
const document = `# 接口同步确认清单\n\n<!-- Generated from Java OpenAPI and frontend mapping. Run frontend/npm run contracts. -->\n\n契约版本 **${spec.info.version}**。本文件由前端同步命令生成；状态以控制器核对后的 OpenAPI 标记为准。${implemented} 个已实现操作（${publicCount} 公共 + ${implemented - publicCount} 内部），${planned} 个规划操作。最新实际验收结论见 [最新验收记录](./最新验收记录.md)，当前开发边界见 [实施计划](./实施计划.md)。\n\n| 方法与路径 | 后端状态 | 成功 Schema | Vue 对应范围 |\n| --- | --- | --- | --- |\n${rows.join('\n')}\n\nJava 请求/返回明细见 [接口文档](./后端接口与返回数据.md)。前端只使用已实现的公共接口；上传与任务仍受 MySQL 环境开关和持久化授权限制。规划接口没有可用 Controller，不能从通用 ApiResponse 推断 data 已实现。\n\n当前开放问题见 [技术债清单](./技术债清单.md)。Java JSON 整数协议保持；Vue 拒绝超出安全整数范围的 ID，不静默舍入。\n\n同步检查：\n\n\`\`\`powershell\nSet-Location frontend\nnpm run contracts:check\n\`\`\`\n\n检查同时比较 TypeScript 类型、响应校验 Schema 和本清单，漂移时退出非零且不写文件。文档同步不代表完整业务或 RAG 质量验收通过。\n`
outputs.set('../docs/接口同步确认清单.md', document)
for (const [path, content] of outputs) {
    const target = resolve(directory, path)
    if (process.argv.includes('--check')) {
        let current = ''
        try {
            current = await readFile(target, 'utf8')
        } catch {
            /* Missing output is drift. */
        }
        if (current !== content) throw new Error('Frontend contract drift: run npm run contracts')
    } else {
        await mkdir(dirname(target), { recursive: true })
        await writeFile(target, content)
    }
}
console.log(
    `Java ${spec.info.version}: ${Object.keys(operations).length} public operations synchronized`,
)
