import { test, expect } from '@playwright/test'
import { mkdir, writeFile } from 'node:fs/promises'
import {
    ApiClient,
    ApiError,
    type Observation,
    type TokenData,
    type KnowledgeBase,
    type AclEntry,
} from '../../src/api/client'

const observations: Observation[] = []
const reportDirectory = `reports/${process.env.ACCEPTANCE_RUN_TAG}`
const api = () =>
    new ApiClient(
        ((path: string, options: RequestInit) =>
            fetch(`http://127.0.0.1:18881${path}`, options)) as typeof fetch,
        (value) => observations.push(value),
    )
test.beforeAll(async () => {
    await mkdir(reportDirectory, { recursive: true })
})
test.afterAll(async () => {
    await writeFile(
        `${reportDirectory}/java-return-consistency.json`,
        JSON.stringify(
            {
                executed_at_utc: new Date().toISOString(),
                contract_version: '1.2.1',
                scope: 'Real Java HTTP through generated response validators; browser flows are reported separately.',
                all_observed_responses_valid:
                    observations.length > 0 && observations.every((value) => value.contractValid),
                observations,
                blocked: [
                    'Persisted login-to-upload authorization',
                    'Public chat/history/audit and task SSE/retry/cancel',
                    'Real semantic RAG quality',
                ],
            },
            null,
            2,
        ) + '\n',
    )
})
async function signIn(client: ApiClient, phone: string) {
    await client.request('sendSmsCode', { auth: false, body: { phone } })
    const token = await client.request<TokenData>('smsLogin', {
        auth: false,
        body: { phone, code: '123456' },
    })
    client.setSession(token)
}
test('real public API returns conform for success, nulls, empty states and errors', async () => {
    const client = api()
    expect(await client.request('health', { auth: false })).toMatchObject({ status: 'UP' })
    await expect(
        client.request('login', {
            auth: false,
            body: { identifier: 'unprovisioned', password: 'synthetic-password' },
        }),
    ).rejects.toMatchObject({ code: 'AUTHENTICATION_FAILED', status: 401 })
    await signIn(client, '13900005001')
    expect(await client.request('currentTenant')).toMatchObject({ id: 1 })
    expect(await client.request('listKnowledgeBases')).toMatchObject({
        items: [],
        nextCursor: null,
    })
    const kb = await client.request<KnowledgeBase>('createKnowledgeBase', {
        body: { name: 'HTTP contract example', description: null, default_visibility: null },
    })
    expect(kb).toMatchObject({ description: null, defaultVisibility: 'PRIVATE', tenantId: 1 })
    await expect(
        client.request('createKnowledgeBase', { body: { name: ' ' } }),
    ).rejects.toMatchObject({ status: 400 })
    const params = { knowledgeBaseId: kb.id }
    expect(await client.request('listKnowledgeBaseAcl', { params })).toEqual([])
    expect(
        await client.request<AclEntry>('grantKnowledgeBaseAcl', {
            params,
            body: { scope_type: 'TENANT', principal_user_id: null },
        }),
    ).toMatchObject({ scopeType: 'TENANT', principalUserId: null, principalDepartmentId: null })
    await expect(
        client.request('grantKnowledgeBaseAcl', { params, body: { scope_type: 'USER' } }),
    ).rejects.toMatchObject({ status: 400 })
    expect((await client.request<AclEntry[]>('listKnowledgeBaseAcl', { params })).length).toBe(1)
    const rotated = await client.request<TokenData>('refreshToken', {
        auth: false,
        body: { refresh_token: client.session!.refresh_token },
    })
    client.setSession(rotated)
    const form = new FormData()
    form.set('knowledge_base_id', String(kb.id))
    form.set('file', new Blob(['Synthetic']), 'example.txt')
    await expect(
        client.request('uploadDocument', {
            body: form,
            headers: { 'Idempotency-Key': crypto.randomUUID() },
        }),
    ).rejects.toMatchObject({ status: 404 })
    await expect(client.request('getTask', { params: { taskId: 123 } })).rejects.toMatchObject({
        status: 404,
    })
    await client.logout()
    expect(client.session).toBeNull()
    await expect(
        client.request('refreshToken', {
            auth: false,
            body: { refresh_token: rotated.refresh_token },
        }),
    ).rejects.toMatchObject({ status: 401 })
})
test('browser uses real Java login, knowledge and ACL with safe content rendering', async ({
    page,
}) => {
    const paths: string[] = []
    page.on('request', (request) => {
        if (['fetch', 'xhr'].includes(request.resourceType())) {
            paths.push(new URL(request.url()).pathname)
        }
    })
    await page.goto('/')
    await page.screenshot({ path: `${reportDirectory}/login-desktop.png` })
    await page.getByLabel('手机号', { exact: true }).fill('13900005002')
    await page.getByRole('button', { name: '获取验证码', exact: true }).click()
    await expect(page.getByRole('status')).toContainText('请求已受理')
    await page.getByLabel('验证码', { exact: true }).fill('123456')
    await page.getByRole('button', { name: '登录工作台 →' }).click()
    await expect(page.getByRole('heading', { name: '工作总览', exact: true })).toBeVisible()
    await page.locator('nav').getByRole('button', { name: '知识库', exact: true }).click()
    await page.getByRole('button', { name: '新建知识库' }).click()
    const name = '<script>window.__unsafe=true</script>'
    await page.getByLabel('名称', { exact: true }).fill(name)
    await page.getByLabel('描述', { exact: true }).fill('浏览器真实接口验收')
    await page.getByRole('button', { name: '创建知识库', exact: true }).click()
    await expect(page.getByRole('cell').filter({ hasText: name })).toBeVisible()
    expect(await page.evaluate(() => (window as any).__unsafe)).toBeUndefined()
    await page
        .getByRole('row')
        .filter({ hasText: name })
        .getByRole('button', { name: '管理授权 →' })
        .click()
    await expect(page.getByRole('heading', { name: '尚无额外授权' })).toBeVisible()
    await page.getByRole('button', { name: '添加授权', exact: true }).click()
    await expect(page.getByRole('status')).toContainText('访问授权已添加')
    await expect(page.locator('tbody tr')).toHaveCount(1)
    await page.screenshot({ path: `${reportDirectory}/access-desktop.png` })
    await page.locator('nav').getByRole('button', { name: '文档上传' }).click()
    await expect(page.getByRole('heading', { name: '文档上传尚未在当前环境启用' })).toBeVisible()
    await page.locator('nav').getByRole('button', { name: '任务进度' }).click()
    await expect(page.getByRole('heading', { name: '任务查询需要 MySQL 环境' })).toBeVisible()
    expect(paths.length).toBeGreaterThan(0)
    expect(paths.every((path) => path.startsWith('/api/v1/'))).toBe(true)
    await page.getByRole('button', { name: '退出登录' }).click()
    await expect(page.getByRole('heading', { name: '登录工作台' })).toBeVisible()
    expect(
        await page.evaluate(() => ({ local: localStorage.length, session: sessionStorage.length })),
    ).toEqual({ local: 0, session: 0 })
})
test('browser displays actual login errors and refresh discards session', async ({ page }) => {
    await page.goto('/')
    await page.getByRole('tab', { name: '密码登录' }).click()
    await page.getByLabel('账号', { exact: true }).fill('not-provisioned')
    await page.getByLabel('密码', { exact: true }).fill('synthetic-password')
    await page.getByRole('button', { name: '登录工作台 →' }).click()
    await expect(page.getByRole('alert')).toContainText('AUTHENTICATION_FAILED')
    await page.getByRole('tab', { name: '验证码登录' }).click()
    await page.getByLabel('手机号', { exact: true }).fill('13900005003')
    await page.getByRole('button', { name: '获取验证码', exact: true }).click()
    await expect(page.getByRole('status')).toContainText('请求已受理')
    await page.getByLabel('验证码', { exact: true }).fill('123456')
    await page.getByRole('button', { name: '登录工作台 →' }).click()
    await expect(page.getByRole('heading', { name: '工作总览', exact: true })).toBeVisible()
    await page.reload()
    await expect(page.getByRole('heading', { name: '登录工作台' })).toBeVisible()
})
test('mobile login fits without horizontal overflow', async ({ page }) => {
    await page.setViewportSize({ width: 390, height: 844 })
    await page.goto('/')
    await expect(page.getByRole('heading', { name: '登录工作台' })).toBeVisible()
    expect(
        await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth),
    ).toBe(true)
})
