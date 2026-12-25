import Ajv2020 from 'ajv/dist/2020.js'
import contract from './contract.json' with { type: 'json' }
import type { components } from './generated'

export type TokenData = components['schemas']['AuthTokenData']
export type KnowledgeBase = components['schemas']['KnowledgeBase']
export type AclEntry = components['schemas']['KnowledgeBaseAclEntry']
export type Task = components['schemas']['TaskData']
export type Upload = components['schemas']['DocumentUploadData']
export type Tenant = components['schemas']['Tenant']
export type Operation = keyof typeof contract.operations
export interface Observation {
    operation: Operation
    status: number
    contractValid: boolean
    requestId: string
}
export class ApiError extends Error {
    constructor(
        public code: string,
        message: string,
        public requestId = '',
        public status = 0,
    ) {
        super(message)
    }
}

const ajv = new Ajv2020({ strict: false, allErrors: true, validateFormats: true })
ajv.addFormat('int64', { type: 'number', validate: Number.isSafeInteger })
ajv.addFormat('uuid', {
    type: 'string',
    validate: (value) =>
        /^[0-9a-f]{8}-[0-9a-f]{4}-[1-8][0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/i.test(value),
})
ajv.addSchema({ $id: 'java-contract', components: contract.components })
const validators = new Map<string, ReturnType<typeof ajv.compile>>()
function validate(schema: unknown, body: unknown) {
    const key = JSON.stringify(schema)
    let check = validators.get(key)
    if (!check) {
        // Local references resolve against the same generated contract as the TypeScript types.
        const serialized = key.replaceAll('#/components/', 'java-contract#/components/')
        check = ajv.compile(JSON.parse(serialized))
        validators.set(key, check)
    }
    return check(body)
}
function safeNumbers(value: unknown): void {
    if (
        typeof value === 'number' &&
        (!Number.isFinite(value) || (Number.isInteger(value) && !Number.isSafeInteger(value)))
    ) {
        throw new Error('Unsafe numeric response')
    }
    if (Array.isArray(value)) value.forEach(safeNumbers)
    else if (value && typeof value === 'object') Object.values(value).forEach(safeNumbers)
}
export function positiveId(value: string): number {
    if (!/^[1-9][0-9]*$/.test(value) || BigInt(value) > BigInt(Number.MAX_SAFE_INTEGER)) {
        throw new ApiError('INVALID_ARGUMENT', 'ID 必须是 JavaScript 安全整数范围内的正整数。')
    }
    return Number(value)
}

interface Options {
    body?: unknown
    params?: Record<string, number>
    auth?: boolean
    token?: string
    headers?: Record<string, string>
    signal?: AbortSignal
    retry?: boolean
}
export class ApiClient {
    private tokens: TokenData | null = null
    private epoch = 0
    private refreshPromise: Promise<void> | null = null
    constructor(
        private fetcher: typeof fetch = fetch,
        private observer: (entry: Observation) => void = () => {},
        private sessionChanged: (tokens: TokenData | null) => void = () => {},
    ) {}
    get session() {
        return this.tokens
    }
    setSession(tokens: TokenData | null) {
        this.epoch++
        this.tokens = tokens
        this.sessionChanged(tokens)
    }
    private async refresh() {
        if (this.refreshPromise) return this.refreshPromise
        const originalEpoch = this.epoch
        const refreshToken = this.tokens?.refresh_token
        if (!refreshToken) throw new ApiError('AUTHENTICATION_FAILED', '会话已结束，请重新登录。')
        const pending = (async () => {
            try {
                const next = await this.request<TokenData>('refreshToken', {
                    auth: false,
                    body: { refresh_token: refreshToken },
                })
                if (originalEpoch !== this.epoch)
                    throw new ApiError('SESSION_CHANGED', '会话已变更。')
                // Rotation belongs to the same session; do not invalidate concurrent read attempts.
                this.tokens = next
                this.sessionChanged(next)
            } catch (error) {
                if (originalEpoch === this.epoch) this.setSession(null)
                throw error
            }
        })()
        this.refreshPromise = pending
        try {
            await pending
        } finally {
            if (this.refreshPromise === pending) this.refreshPromise = null
        }
    }
    async logout() {
        const access = this.tokens?.access_token
        this.setSession(null)
        if (access) await this.request<void>('logout', { auth: false, token: access })
    }
    async request<T>(operation: Operation, options: Options = {}): Promise<T> {
        const entry = contract.operations[operation] as {
            method: string
            path: string
            responses: Record<string, any>
        }
        if (!entry) throw new ApiError('UNAVAILABLE', '该接口尚未实现。')
        const isProtected =
            options.auth ??
            !['login', 'refreshToken', 'smsLogin', 'sendSmsCode', 'health'].includes(operation)
        const epoch = this.epoch
        if (isProtected && !this.tokens) throw new ApiError('AUTHENTICATION_FAILED', '请先登录。')
        const path = entry.path.replace(/\{(\w+)\}/g, (_, name) =>
            String(options.params?.[name] ?? ''),
        )
        if (/\{/.test(path) || (path.endsWith('/acl') && !options.params?.knowledgeBaseId))
            throw new ApiError('INVALID_ARGUMENT', '缺少资源 ID。')
        const headers: Record<string, string> = {
            'X-Request-Id': crypto.randomUUID(),
            ...options.headers,
        }
        const access = options.token ?? (isProtected ? this.tokens?.access_token : null)
        if (access) headers.Authorization = `Bearer ${access}`
        let body: BodyInit | undefined
        if (options.body instanceof FormData) body = options.body
        else if (options.body !== undefined) {
            headers['Content-Type'] = 'application/json'
            body = JSON.stringify(options.body)
        }
        const timeout = new AbortController()
        const timer = setTimeout(
            () => timeout.abort(),
            operation === 'uploadDocument' ? 60000 : 20000,
        )
        let response: Response
        try {
            response = await this.fetcher.call(globalThis, path, {
                method: entry.method,
                headers,
                body,
                cache: 'no-store',
                signal: options.signal
                    ? AbortSignal.any([options.signal, timeout.signal])
                    : timeout.signal,
            })
        } catch {
            clearTimeout(timer)
            throw new ApiError(
                options.signal?.aborted ? 'ABORTED' : 'NETWORK_ERROR',
                options.signal?.aborted ? '请求已停止。' : '无法连接服务或请求超时，请检查后端。',
            )
        }
        const requestId = response.headers.get('X-Request-Id') ?? ''
        if (isProtected && epoch !== this.epoch) {
            clearTimeout(timer)
            throw new ApiError('SESSION_CHANGED', '会话已变更。', requestId)
        }
        let payload: any
        let valid = false
        try {
            const raw = await response.text()
            if (response.status === 204)
                valid = !!entry.responses['204'] && raw === '' && !!requestId
            else {
                if (!response.headers.get('content-type')?.includes('application/json'))
                    throw new Error('Not JSON')
                payload = JSON.parse(raw)
                safeNumbers(payload)
                let definition = entry.responses[String(response.status)]
                if (definition?.$ref)
                    definition = (contract.components.responses as any)[
                        definition.$ref.split('/').at(-1)
                    ]
                const schema =
                    definition?.content?.['application/json']?.schema ??
                    (!response.ok ? { $ref: '#/components/schemas/ErrorResponse' } : undefined)
                valid =
                    !!schema &&
                    validate(schema, payload) &&
                    !!requestId &&
                    payload.request_id === requestId
            }
        } catch {
            valid = false
        } finally {
            clearTimeout(timer)
        }
        this.observer({ operation, status: response.status, contractValid: valid, requestId })
        if (isProtected && epoch !== this.epoch)
            throw new ApiError('SESSION_CHANGED', '会话已变更。', requestId)
        if (!valid)
            throw new ApiError(
                'API_CONTRACT_MISMATCH',
                '服务返回与接口契约不一致，已停止使用该响应。',
                requestId,
                response.status,
            )
        if (response.status === 401 && isProtected && !options.retry) {
            await this.refresh()
            if (entry.method === 'GET')
                return this.request<T>(operation, { ...options, retry: true })
            throw new ApiError(
                'CONFIRM_RETRY',
                '会话已更新，请重新确认提交；本次操作未自动重发。',
                requestId,
                401,
            )
        }
        if (!response.ok) {
            if (response.status === 401 && isProtected) this.setSession(null)
            throw new ApiError(payload.code, payload.message, requestId, response.status)
        }
        return payload?.data as T
    }
}
