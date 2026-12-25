import { loadEnv } from 'vite'
import { defineConfig } from 'vitest/config'
import vue from '@vitejs/plugin-vue'

export default defineConfig(({ mode }) => {
    const env = loadEnv(mode, process.cwd(), '')
    return {
        plugins: [vue()],
        server: {
            port: 5173,
            strictPort: true,
            proxy: {
                '/api/v1': {
                    target: env.JAVA_API_PROXY_TARGET || 'http://127.0.0.1:8080',
                    changeOrigin: true,
                },
            },
        },
        test: { include: ['tests/unit/**/*.test.ts'] },
    }
})
