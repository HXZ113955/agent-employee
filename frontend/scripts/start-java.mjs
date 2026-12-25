import { spawn } from 'node:child_process'
import { writeFileSync } from 'node:fs'
import { fileURLToPath } from 'node:url'

const directory = fileURLToPath(new URL('../../java-api/', import.meta.url))
const env = Object.fromEntries(
    Object.entries(process.env).filter(
        ([name]) => !/^(JWT_|AUTH_|SPRING_|DB_|DOCUMENT_|JAVA_MINIO_|RAG_)/.test(name),
    ),
)
const child = spawn(
    'java',
    [
        '-jar',
        'target/java-api-0.0.1-SNAPSHOT.jar',
        '--server.port=18881',
        '--server.address=127.0.0.1',
    ],
    {
        cwd: directory,
        stdio: 'inherit',
        env: {
            ...env,
            SPRING_PROFILES_ACTIVE: 'dev',
            AUTH_SMS_FIXED_CODE: '123456',
            JWT_USER_SECRET: 'vue-user-disposable-fixture-012345678901234567890',
            JWT_SERVICE_SECRET: 'vue-service-disposable-fixture-012345678901234567',
            JWT_CALLBACK_SECRET: 'vue-callback-disposable-fixture-01234567890123456',
        },
    },
)
writeFileSync(
    new URL('../../java-api/target/vue-e2e-server.pid', import.meta.url),
    String(child.pid),
)
process.on('exit', () => child.kill())
for (const signal of ['SIGINT', 'SIGTERM'])
    process.on(signal, () => {
        child.kill()
        process.exit(0)
    })
child.on('exit', (code) => process.exit(code ?? 1))
