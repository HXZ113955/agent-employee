import { defineConfig } from '@playwright/test'

const runTag = process.env.ACCEPTANCE_RUN_TAG || new Date().toISOString().replace(/[:.]/g, '-')
if (!/^[A-Za-z0-9_-]+$/.test(runTag)) throw new Error('Invalid acceptance run tag')
process.env.ACCEPTANCE_RUN_TAG = runTag

export default defineConfig({
    testDir: './tests/e2e',
    fullyParallel: false,
    workers: 1,
    timeout: 45000,
    reporter: [['list'], ['junit', { outputFile: `reports/${runTag}/vue-e2e.xml` }]],
    use: {
        baseURL: 'http://127.0.0.1:15173',
        browserName: 'chromium',
        channel: process.env.E2E_BROWSER_CHANNEL || undefined,
        trace: 'off',
        screenshot: 'off',
        video: 'off',
    },
    webServer: [
        {
            command: 'node scripts/start-java.mjs',
            url: 'http://127.0.0.1:18881/api/v1/health',
            timeout: 60000,
            reuseExistingServer: false,
        },
        {
            command: 'npm run dev -- --port 15173',
            url: 'http://127.0.0.1:15173',
            timeout: 60000,
            reuseExistingServer: false,
            env: {
                JAVA_API_PROXY_TARGET: 'http://127.0.0.1:18881',
                VITE_DOCUMENT_TASK_ENABLED: 'false',
            },
        },
    ],
})
