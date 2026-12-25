import { describe, expect, it, vi } from 'vitest'
import { ApiClient, positiveId, type TokenData } from '../../src/api/client'

const tokens = (access = 'old'): TokenData => ({
    access_token: access,
    refresh_token: 'rotating-refresh',
    token_type: 'Bearer',
    expires_in: 900,
    user: { id: 1001, tenant_id: 1, phone: '13900000001', email: null },
})
function reply(data: unknown, status = 200, code = 'OK') {
    return new Response(
        JSON.stringify({
            request_id: 'unit-request',
            code,
            message: code === 'OK' ? 'Success' : 'Denied',
            data,
        }),
        { status, headers: { 'Content-Type': 'application/json', 'X-Request-Id': 'unit-request' } },
    )
}
describe('Java response contract and request safety', () => {
    it('rejects missing stable return fields instead of creating empty UI data', async () => {
        const client = new ApiClient(
            vi.fn().mockResolvedValue(reply({ items: [] })) as typeof fetch,
        )
        client.setSession(tokens())
        await expect(client.request('listKnowledgeBases')).rejects.toMatchObject({
            code: 'API_CONTRACT_MISMATCH',
        })
    })
    it('rejects rounded large IDs and parses only safe positive request IDs', async () => {
        const client = new ApiClient(
            vi
                .fn()
                .mockResolvedValue(
                    reply({ id: 9007199254740992, name: 'Unsafe', status: 'ACTIVE' }),
                ) as typeof fetch,
        )
        client.setSession(tokens())
        await expect(client.request('currentTenant')).rejects.toMatchObject({
            code: 'API_CONTRACT_MISMATCH',
        })
        for (const value of ['0', '-1', '01', '1.5', '9007199254740993'])
            expect(() => positiveId(value)).toThrow()
        expect(positiveId('9007199254740991')).toBe(Number.MAX_SAFE_INTEGER)
    })
    it('requires HTTP and envelope request IDs to match', async () => {
        const response = reply({ status: 'UP', service: 'java-api', version: '0.0.1-SNAPSHOT' })
        response.headers.set('X-Request-Id', 'different')
        await expect(
            new ApiClient(vi.fn().mockResolvedValue(response) as typeof fetch).request('health'),
        ).rejects.toMatchObject({ code: 'API_CONTRACT_MISMATCH' })
    })
    it('rejects non-JSON proxy responses without exposing their body', async () => {
        const client = new ApiClient(
            vi.fn().mockResolvedValue(new Response('<private>', { status: 502 })) as typeof fetch,
        )
        await expect(client.request('health')).rejects.toMatchObject({
            code: 'API_CONTRACT_MISMATCH',
        })
    })
    it('preserves field names and nulls from Java', async () => {
        const kb = {
            id: 3,
            tenantId: 1,
            ownerUserId: 1001,
            name: 'Example',
            description: null,
            status: 'ACTIVE',
            defaultVisibility: 'PRIVATE',
        }
        const client = new ApiClient(
            vi.fn().mockResolvedValue(reply({ items: [kb], nextCursor: null })) as typeof fetch,
        )
        client.setSession(tokens())
        expect(await client.request('listKnowledgeBases')).toEqual({
            items: [kb],
            nextCursor: null,
        })
    })
    it('accepts logout 204 only with empty body and clears session first', async () => {
        const fetcher = vi
            .fn()
            .mockResolvedValue(
                new Response(null, { status: 204, headers: { 'X-Request-Id': 'logout-id' } }),
            )
        const client = new ApiClient(fetcher as typeof fetch)
        client.setSession(tokens())
        await client.logout()
        expect(client.session).toBeNull()
        expect(fetcher.mock.calls[0][1].headers.Authorization).toBe('Bearer old')
    })
    it('rejects an undocumented empty success status', async () => {
        const client = new ApiClient(
            vi
                .fn()
                .mockResolvedValue(
                    new Response(null, { status: 204, headers: { 'X-Request-Id': 'health-id' } }),
                ) as typeof fetch,
        )
        await expect(client.request('health')).rejects.toMatchObject({
            code: 'API_CONTRACT_MISMATCH',
        })
    })
    it('discards a protected response when logout happens during body reading', async () => {
        let release!: () => void
        const body = new Promise<string>((resolve) => {
            release = () =>
                resolve(
                    JSON.stringify({
                        request_id: 'late-read',
                        code: 'OK',
                        message: 'Success',
                        data: { id: 1, name: 'Private tenant', status: 'ACTIVE' },
                    }),
                )
        })
        const response = new Response(null, {
            headers: { 'Content-Type': 'application/json', 'X-Request-Id': 'late-read' },
        })
        response.text = () => body
        const client = new ApiClient(vi.fn().mockResolvedValue(response) as typeof fetch)
        client.setSession(tokens())
        const read = client.request('currentTenant')
        const outcome = expect(read).rejects.toMatchObject({ code: 'SESSION_CHANGED' })
        await Promise.resolve()
        await Promise.resolve()
        client.setSession(null)
        release()
        await outcome
        expect(client.session).toBeNull()
    })
    it('uses one rotating refresh for concurrent expired reads', async () => {
        let refreshes = 0
        const fetcher = vi.fn(async (path, options) => {
            if (path === '/api/v1/auth/refresh') {
                refreshes++
                await new Promise((resolve) => setTimeout(resolve, 10))
                return reply(tokens('new'))
            }
            if ((options!.headers as Record<string, string>).Authorization === 'Bearer old')
                return reply(null, 401, 'AUTHENTICATION_FAILED')
            return reply({ id: 1, name: 'Tenant', status: 'ACTIVE' })
        }) as typeof fetch
        const client = new ApiClient(fetcher)
        client.setSession(tokens())
        const result = await Promise.all([
            client.request('currentTenant'),
            client.request('currentTenant'),
        ])
        expect(result).toHaveLength(2)
        expect(refreshes).toBe(1)
    })
    it('refreshes but never automatically repeats a mutation', async () => {
        let mutations = 0
        const client = new ApiClient(
            vi.fn(async (path) => {
                if (path === '/api/v1/auth/refresh') return reply(tokens('new'))
                mutations++
                return reply(null, 401, 'AUTHENTICATION_FAILED')
            }) as typeof fetch,
        )
        client.setSession(tokens())
        await expect(
            client.request('createKnowledgeBase', { body: { name: 'Example' } }),
        ).rejects.toMatchObject({ code: 'CONFIRM_RETRY' })
        expect(mutations).toBe(1)
    })
    it('cannot restore a logged-out session with a late refresh', async () => {
        let release!: () => void
        const wait = new Promise<void>((resolve) => {
            release = resolve
        })
        const client = new ApiClient(
            vi.fn(async (path) => {
                if (path === '/api/v1/auth/refresh') {
                    await wait
                    return reply(tokens('new'))
                }
                if (path === '/api/v1/auth/logout')
                    return new Response(null, {
                        status: 204,
                        headers: { 'X-Request-Id': 'logout-id' },
                    })
                return reply(null, 401, 'AUTHENTICATION_FAILED')
            }) as typeof fetch,
        )
        client.setSession(tokens())
        const read = client.request('currentTenant')
        const outcome = expect(read).rejects.toMatchObject({ code: 'SESSION_CHANGED' })
        await new Promise((resolve) => setTimeout(resolve, 10))
        await client.logout()
        release()
        await outcome
        expect(client.session).toBeNull()
    })
    it('sends FormData without forcing a multipart boundary and retains the idempotency key', async () => {
        const fetcher = vi.fn().mockResolvedValue(
            reply(
                {
                    task_id: 5,
                    document_id: 7,
                    request_id: '39fe3aa0-4515-47b4-8c23-a22dd9b9cdaf',
                },
                202,
            ),
        )
        const client = new ApiClient(fetcher as typeof fetch)
        client.setSession(tokens())
        const form = new FormData()
        form.set('file', new Blob(['Example']), 'example.txt')
        await client.request('uploadDocument', {
            body: form,
            headers: { 'Idempotency-Key': 'same-logical-upload' },
        })
        const options = fetcher.mock.calls[0][1]
        expect(options.headers['Content-Type']).toBeUndefined()
        expect(options.body).toBe(form)
        expect(options.headers['Idempotency-Key']).toBe('same-logical-upload')
    })
    it('reports a sanitized network failure', async () => {
        const client = new ApiClient(
            vi.fn().mockRejectedValue(new Error('private upstream details')) as typeof fetch,
        )
        await expect(client.request('health')).rejects.toMatchObject({ code: 'NETWORK_ERROR' })
    })
})
