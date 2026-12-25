<script setup lang="ts">
import { computed, onUnmounted, ref } from 'vue'
import {
    ApiClient,
    ApiError,
    positiveId,
    type TokenData,
    type KnowledgeBase,
    type AclEntry,
    type Tenant,
    type Task,
    type Upload,
} from './api/client'

type Page = 'overview' | 'knowledge' | 'access' | 'upload' | 'tasks'
const session = ref<TokenData | null>(null)
const error = ref<ApiError | null>(null)
const notice = ref('')
const busy = ref(false)
const page = ref<Page>('overview')
const tenant = ref<Tenant | null>(null)
const knowledge = ref<KnowledgeBase[]>([])
const grants = ref<AclEntry[]>([])
const health = ref<{ status: string; service: string; version: string } | null>(null)
const selectedKb = ref('')
const search = ref('')
const loginMode = ref<'sms' | 'password'>('sms')
const identifier = ref('')
const password = ref('')
const phone = ref('')
const code = ref('')
const tenantChoice = ref('')
const cooldown = ref(0)
const showCreate = ref(false)
const kbName = ref('')
const kbDescription = ref('')
const visibility = ref<'PRIVATE' | 'DEPARTMENT' | 'TENANT'>('PRIVATE')
const scope = ref<'TENANT' | 'USER' | 'DEPARTMENT'>('TENANT')
const principalId = ref('')
const file = ref<File | null>(null)
const title = ref('')
const inputFile = ref<HTMLInputElement | null>(null)
const lastUpload = ref<Upload | null>(null)
const taskId = ref('')
const task = ref<Task | null>(null)
const polling = ref(false)
const documentEnabled = import.meta.env.VITE_DOCUMENT_TASK_ENABLED === 'true'
const navigation: { id: Page; title: string; icon: string }[] = [
    { id: 'overview', title: '工作总览', icon: '◫' },
    { id: 'knowledge', title: '知识库', icon: '▤' },
    { id: 'access', title: '访问授权', icon: '◎' },
    { id: 'upload', title: '文档上传', icon: '↑' },
    { id: 'tasks', title: '任务进度', icon: '◷' },
]
const labels = { PRIVATE: '私有', DEPARTMENT: '部门', TENANT: '租户', USER: '用户' }
const statuses: Record<string, string> = {
    PENDING: '等待处理',
    PROCESSING: '解析中',
    INDEXING: '索引中',
    RETRYING: '重试中',
    SUCCESS: '已完成',
    FAILED: '处理失败',
    CANCELLED: '已取消',
}
const visibleKnowledge = computed(() =>
    knowledge.value.filter((kb) => kb.name.toLowerCase().includes(search.value.toLowerCase())),
)
const selected = computed(() => knowledge.value.find((kb) => String(kb.id) === selectedKb.value))
let uiEpoch = 0
let cooldownTimer: ReturnType<typeof setInterval> | undefined
let pollTimer: ReturnType<typeof setTimeout> | undefined
let taskController: AbortController | undefined
let uploadKey = ''
let cooldownDeadline = 0
function stopPolling() {
    polling.value = false
    clearTimeout(pollTimer)
    taskController?.abort()
    taskController = undefined
}
function clearData() {
    uiEpoch++
    stopPolling()
    tenant.value = null
    knowledge.value = []
    grants.value = []
    selectedKb.value = ''
    lastUpload.value = null
    task.value = null
    taskId.value = ''
    page.value = 'overview'
    file.value = null
    title.value = ''
    uploadKey = ''
    showCreate.value = false
    search.value = ''
    kbName.value = ''
    kbDescription.value = ''
    visibility.value = 'PRIVATE'
    scope.value = 'TENANT'
    principalId.value = ''
    error.value = null
    notice.value = ''
}
const api = new ApiClient(
    fetch,
    () => {},
    (value) => {
        if (
            !value ||
            session.value?.user.id !== value.user.id ||
            session.value?.user.tenant_id !== value.user.tenant_id
        )
            clearData()
        session.value = value
    },
)
async function action(operation: () => Promise<void>) {
    if (busy.value) return
    busy.value = true
    error.value = null
    notice.value = ''
    try {
        await operation()
    } catch (cause) {
        if (!(cause instanceof ApiError && ['ABORTED', 'SESSION_CHANGED'].includes(cause.code))) {
            error.value =
                cause instanceof ApiError
                    ? cause
                    : new ApiError('CLIENT_ERROR', '操作失败，请检查输入并重试。')
        }
    } finally {
        busy.value = false
    }
}
function openKnowledgeCreate() {
    if (busy.value) return
    navigate('knowledge')
    showCreate.value = true
}
function openAccess(id: number) {
    if (busy.value) return
    selectedKb.value = String(id)
    navigate('access')
}
async function openUploadedTask() {
    await navigate('tasks')
    await queryTask()
}
async function loadKnowledge() {
    const epoch = uiEpoch
    const result = await api.request<{ items: KnowledgeBase[]; nextCursor: null }>(
        'listKnowledgeBases',
    )
    if (epoch !== uiEpoch) return
    knowledge.value = result.items
    if (!result.items.some((kb) => String(kb.id) === selectedKb.value))
        selectedKb.value = String(result.items[0]?.id ?? '')
}
async function login() {
    await action(async () => {
        const optionalTenant = tenantChoice.value
            ? { tenant_id: positiveId(tenantChoice.value) }
            : {}
        const tokens =
            loginMode.value === 'sms'
                ? await api.request<TokenData>('smsLogin', {
                      auth: false,
                      body: { phone: phone.value, code: code.value, ...optionalTenant },
                  })
                : await api.request<TokenData>('login', {
                      auth: false,
                      body: {
                          identifier: identifier.value,
                          password: password.value,
                          ...optionalTenant,
                      },
                  })
        api.setSession(tokens)
        password.value = ''
        code.value = ''
        tenant.value = await api.request<Tenant>('currentTenant')
        await loadKnowledge()
        health.value = await api.request('health', { auth: false })
    })
}
async function sendCode() {
    await action(async () => {
        const response = await api.request<{ accepted: true; cooldown_seconds: number }>(
            'sendSmsCode',
            { auth: false, body: { phone: phone.value } },
        )
        cooldownDeadline = Date.now() + response.cooldown_seconds * 1000
        cooldown.value = response.cooldown_seconds
        clearInterval(cooldownTimer)
        cooldownTimer = setInterval(() => {
            cooldown.value = Math.max(0, Math.ceil((cooldownDeadline - Date.now()) / 1000))
            if (!cooldown.value) clearInterval(cooldownTimer)
        }, 500)
        notice.value = '验证码请求已受理。开发环境请使用管理员配置的测试验证码。'
    })
}
async function createKnowledge() {
    await action(async () => {
        const created = await api.request<KnowledgeBase>('createKnowledgeBase', {
            body: {
                name: kbName.value,
                description: kbDescription.value || null,
                default_visibility: visibility.value,
            },
        })
        await loadKnowledge()
        selectedKb.value = String(created.id)
        showCreate.value = false
        kbName.value = ''
        kbDescription.value = ''
        notice.value = '知识库已创建。'
    })
}
async function loadGrants() {
    const id = selectedKb.value,
        epoch = uiEpoch
    grants.value = []
    const result = await api.request<AclEntry[]>('listKnowledgeBaseAcl', {
        params: { knowledgeBaseId: positiveId(id) },
    })
    if (id === selectedKb.value && epoch === uiEpoch && page.value === 'access')
        grants.value = result
}
async function grant() {
    await action(async () => {
        const principal =
            scope.value === 'TENANT'
                ? {}
                : {
                      [scope.value === 'USER' ? 'principal_user_id' : 'principal_department_id']:
                          positiveId(principalId.value),
                  }
        await api.request<AclEntry>('grantKnowledgeBaseAcl', {
            params: { knowledgeBaseId: positiveId(selectedKb.value) },
            body: { scope_type: scope.value, ...principal },
        })
        await loadGrants()
        principalId.value = ''
        notice.value = '访问授权已添加。'
    })
}
async function navigate(next: Page) {
    if (busy.value) return
    stopPolling()
    page.value = next
    error.value = null
    notice.value = ''
    if (next === 'access') grants.value = []
    if (next === 'access' && selectedKb.value) await action(loadGrants)
}
function changeUpload() {
    uploadKey = ''
    lastUpload.value = null
}
function chooseFile(event: Event) {
    file.value = (event.target as HTMLInputElement).files?.[0] ?? null
    changeUpload()
}
async function upload() {
    await action(async () => {
        if (!documentEnabled) throw new ApiError('UNAVAILABLE', '当前环境未启用文档上传。')
        const value = file.value
        if (
            !value ||
            value.size === 0 ||
            value.size > 20 * 1024 * 1024 ||
            [...value.name].length > 255 ||
            /[/\\\x00-\x1f\x7f-\x9f]/.test(value.name) ||
            !/\.(pdf|docx|md|txt)$/i.test(value.name)
        ) {
            throw new ApiError(
                'INVALID_ARGUMENT',
                '请选择非空的 PDF、DOCX、MD 或 TXT 文件，大小不超过 20 MiB，文件名不超过 255 个字符。',
            )
        }
        if (title.value && !title.value.trim())
            throw new ApiError('INVALID_ARGUMENT', '文档标题不能只包含空白。')
        const form = new FormData()
        form.set('knowledge_base_id', String(positiveId(selectedKb.value)))
        form.set('file', value)
        if (title.value) form.set('title', title.value)
        uploadKey ||= crypto.randomUUID()
        lastUpload.value = await api.request<Upload>('uploadDocument', {
            body: form,
            headers: { 'Idempotency-Key': uploadKey },
        })
        taskId.value = String(lastUpload.value.task_id)
        notice.value = '上传已受理。处理是否成功请以任务最终状态为准。'
    })
}
async function queryTask() {
    stopPolling()
    await action(async () => {
        if (!documentEnabled) throw new ApiError('UNAVAILABLE', '当前环境未启用任务查询。')
        task.value = null
        const id = positiveId(taskId.value)
        taskController = new AbortController()
        task.value = await api.request<Task>('getTask', {
            params: { taskId: id },
            signal: taskController.signal,
        })
        if (!['SUCCESS', 'FAILED', 'CANCELLED'].includes(task.value.status)) {
            polling.value = true
            pollTimer = setTimeout(() => poll(id), 2000)
        }
    })
}
async function poll(id: number) {
    if (!polling.value) return
    try {
        const next = await api.request<Task>('getTask', {
            params: { taskId: id },
            signal: taskController?.signal,
        })
        if (!polling.value) return
        if (!task.value || next.sequence >= task.value.sequence) task.value = next
        if (['SUCCESS', 'FAILED', 'CANCELLED'].includes(next.status)) stopPolling()
        else pollTimer = setTimeout(() => poll(id), 2000)
    } catch (cause) {
        stopPolling()
        if (cause instanceof ApiError && !['ABORTED', 'SESSION_CHANGED'].includes(cause.code))
            error.value = cause
    }
}
onUnmounted(() => {
    stopPolling()
    clearInterval(cooldownTimer)
})
</script>

<template>
    <div v-if="!session" class="login-shell">
        <section class="login-story">
            <a class="brand" href="#"
                ><span class="brand-mark">知</span
                ><span>知序<span class="brand-sub">KNOWLEDGE WORKSPACE</span></span></a
            >
            <div class="story-copy">
                <span class="eyebrow">让知识，有序流动</span>
                <h1>让团队的经验，<br />成为下一步的答案。</h1>
                <p>连接文档、管理知识、明确访问边界。<br />从一个可信的知识库开始。</p>
                <div class="story-graphic">
                    <span>文档</span><i>→</i><span>知识库</span><i>→</i><span>团队</span>
                </div>
            </div>
            <p class="story-foot">企业知识工作台 <span>01 / 开发联调版本</span></p>
        </section>
        <main class="login-form-panel">
            <div class="login-form">
                <span class="eyebrow muted">欢迎回来</span>
                <h2>登录工作台</h2>
                <p class="muted">在当前授权租户内管理你的知识。</p>
                <div class="tabs" role="tablist" aria-label="登录方式">
                    <button
                        role="tab"
                        :aria-selected="loginMode === 'sms'"
                        :class="{ active: loginMode === 'sms' }"
                        @click="loginMode = 'sms'"
                    >
                        验证码登录</button
                    ><button
                        role="tab"
                        :aria-selected="loginMode === 'password'"
                        :class="{ active: loginMode === 'password' }"
                        @click="loginMode = 'password'"
                    >
                        密码登录
                    </button>
                </div>
                <form @submit.prevent="login">
                    <template v-if="loginMode === 'sms'"
                        ><label
                            >手机号<input
                                v-model="phone"
                                autocomplete="tel"
                                inputmode="tel"
                                placeholder="请输入手机号"
                                pattern="(?:\+?86)?1[3-9][0-9]{9}"
                                required /></label
                        ><label
                            >验证码
                            <div class="input-action">
                                <input
                                    v-model="code"
                                    aria-label="验证码"
                                    autocomplete="one-time-code"
                                    inputmode="numeric"
                                    pattern="[0-9]{6}"
                                    maxlength="6"
                                    placeholder="6 位验证码"
                                    required
                                /><button
                                    type="button"
                                    class="secondary"
                                    :disabled="busy || cooldown > 0 || !phone"
                                    @click="sendCode"
                                >
                                    {{ cooldown ? `${cooldown} 秒后重试` : '获取验证码' }}
                                </button>
                            </div></label
                        ></template
                    >
                    <template v-else
                        ><label
                            >账号<input
                                v-model="identifier"
                                autocomplete="username"
                                maxlength="320"
                                placeholder="已开通的手机号或邮箱"
                                required /></label
                        ><label
                            >密码<input
                                v-model="password"
                                type="password"
                                autocomplete="current-password"
                                minlength="8"
                                maxlength="128"
                                required
                                placeholder="请输入密码" /></label
                    ></template>
                    <details class="tenant-choice">
                        <summary>指定租户（可选）</summary>
                        <label
                            >租户 ID<input
                                v-model="tenantChoice"
                                inputmode="numeric"
                                placeholder="多租户账户需要指定租户"
                        /></label>
                    </details>
                    <p v-if="error" class="error-box" role="alert">
                        {{ error.message
                        }}<small
                            >{{ error.code
                            }}<template v-if="error.requestId">
                                · {{ error.requestId }}</template
                            ></small
                        >
                    </p>
                    <p v-if="notice" class="notice" role="status">{{ notice }}</p>
                    <button class="primary wide" :disabled="busy">
                        {{ busy ? '正在连接…' : '登录工作台 →' }}
                    </button>
                </form>
                <p class="login-hint">
                    验证码目前为开发适配器，未接入真实短信。会话仅保存在当前页面内存中，刷新页面后需重新登录。
                </p>
            </div>
            <span class="login-footer">有序沉淀 · 可信协作</span>
        </main>
    </div>
    <div v-else class="workspace">
        <aside class="sidebar">
            <a class="brand" href="#" @click.prevent="navigate('overview')"
                ><span class="brand-mark">知</span
                ><span>知序<span class="brand-sub">KNOWLEDGE WORKSPACE</span></span></a
            ><span class="nav-caption">工作空间</span>
            <nav>
                <button
                    v-for="item in navigation"
                    :disabled="busy"
                    :key="item.id"
                    :class="{ selected: page === item.id }"
                    @click="navigate(item.id)"
                >
                    <span aria-hidden="true">{{ item.icon }}</span
                    >{{ item.title
                    }}<i v-if="item.id === 'upload' && !documentEnabled" class="small-dot"></i>
                </button>
            </nav>
            <div class="sidebar-note">
                <span class="pill">开发联调</span>
                <p>问答、历史与任务事件流<br />等待公共接口实现</p>
            </div>
            <div class="sidebar-user">
                <span class="avatar">{{ session.user.phone.slice(-2) }}</span>
                <div>
                    {{ session.user.phone }}<small>当前租户 #{{ session.user.tenant_id }}</small>
                </div>
            </div>
        </aside>
        <div class="main-area">
            <header class="topbar">
                <div class="breadcrumb">
                    工作空间 <span>/</span> {{ navigation.find((item) => item.id === page)?.title }}
                </div>
                <div class="topbar-right">
                    <span class="connection"
                        ><i></i>{{ health?.status === 'UP' ? '服务已连接' : '连接待确认' }}</span
                    ><button
                        class="text-button"
                        :disabled="busy"
                        @click="action(() => api.logout())"
                    >
                        退出登录
                    </button>
                </div>
            </header>
            <main class="content">
                <div class="page-heading">
                    <div>
                        <span class="eyebrow muted">WORKSPACE / {{ page.toUpperCase() }}</span>
                        <h1>{{ navigation.find((item) => item.id === page)?.title }}</h1>
                        <p>
                            {{
                                {
                                    overview: '让每一份知识，都找到它的位置。',
                                    knowledge: '管理你有权访问的知识库，建立清晰的内容边界。',
                                    access: '为知识库添加明确的租户、部门或用户访问授权。',
                                    upload: '上传文档，并跟踪服务返回的处理任务。',
                                    tasks: '按任务 ID 查询处理阶段与最终状态。',
                                }[page]
                            }}
                        </p>
                    </div>
                    <button
                        v-if="page === 'knowledge'"
                        class="primary"
                        :disabled="busy"
                        @click="showCreate = !showCreate"
                    >
                        ＋ 新建知识库
                    </button>
                </div>
                <p v-if="error" class="error-box" role="alert">
                    {{ error.message
                    }}<small
                        >{{ error.code
                        }}<template v-if="error.requestId">
                            · 请求 {{ error.requestId }}</template
                        ></small
                    >
                </p>
                <p v-if="notice" class="notice" role="status">{{ notice }}</p>

                <template v-if="page === 'overview'">
                    <section class="welcome-card">
                        <div>
                            <span class="eyebrow">你的知识空间</span>
                            <h2>{{ tenant?.name || '当前租户' }}</h2>
                            <p>从整理知识开始，让团队协作更进一步。</p>
                            <button class="secondary" @click="navigate('knowledge')">
                                打开知识库 <span>↗</span>
                            </button>
                        </div>
                        <div class="welcome-art">
                            <div class="paper p1">团队经验<span></span><span></span></div>
                            <div class="paper p2">知识沉淀<span></span><span></span><b>知</b></div>
                        </div>
                    </section>
                    <div class="stats-grid">
                        <article>
                            <span>可访问知识库</span><strong>{{ knowledge.length }}</strong
                            ><small>当前授权范围内</small>
                        </article>
                        <article>
                            <span>当前租户</span><strong>#{{ session.user.tenant_id }}</strong
                            ><small>{{
                                tenant?.status === 'ACTIVE' ? '成员上下文已确认' : '等待服务确认'
                            }}</small>
                        </article>
                        <article>
                            <span>文档处理</span
                            ><strong class="text-stat">{{
                                documentEnabled ? '已配置' : '待启用'
                            }}</strong
                            ><small>{{
                                documentEnabled ? '实际权限由后端校验' : '需要 MySQL 开发环境'
                            }}</small>
                        </article>
                    </div>
                    <section class="card">
                        <div class="section-heading">
                            <h2>最近可见的知识库</h2>
                            <button class="text-button" @click="navigate('knowledge')">
                                查看全部 →
                            </button>
                        </div>
                        <div v-if="!knowledge.length" class="empty">
                            <span>▤</span>
                            <h3>从第一个知识库开始</h3>
                            <p>当前账户还没有可见的知识库。</p>
                            <button class="secondary" @click="openKnowledgeCreate">
                                新建知识库
                            </button>
                        </div>
                        <div v-else class="kb-preview">
                            <button
                                v-for="kb in knowledge.slice(0, 3)"
                                :key="kb.id"
                                @click="openAccess(kb.id)"
                            >
                                <span class="kb-icon">▤</span>
                                <div>
                                    <h3>{{ kb.name }}</h3>
                                    <p>{{ kb.description || '暂无描述' }}</p>
                                </div>
                                <span class="pill">{{ labels[kb.defaultVisibility] }}</span>
                            </button>
                        </div>
                    </section>
                    <section class="scope-note">
                        <span>◎</span>
                        <div>
                            <strong>本期已开放：知识库与访问授权</strong>
                            <p>
                                上传和任务仅用于已配置的开发环境。问答、历史、审计及事件流等待后端实现；真实
                                RAG 质量仍未验收。
                            </p>
                        </div>
                    </section>
                </template>

                <template v-if="page === 'knowledge'">
                    <form
                        v-if="showCreate"
                        class="card form-card"
                        @submit.prevent="createKnowledge"
                    >
                        <div class="section-heading">
                            <h2>新建知识库</h2>
                            <button type="button" class="text-button" @click="showCreate = false">
                                收起
                            </button>
                        </div>
                        <div class="form-grid">
                            <label
                                >名称<input
                                    v-model="kbName"
                                    maxlength="255"
                                    required
                                    placeholder="例如：产品与交付知识" /></label
                            ><label
                                >默认可见范围<select v-model="visibility">
                                    <option value="PRIVATE">私有</option>
                                    <option value="DEPARTMENT">部门</option>
                                    <option value="TENANT">租户</option>
                                </select></label
                            ><label class="full-width"
                                >描述<textarea
                                    v-model="kbDescription"
                                    maxlength="2000"
                                    placeholder="描述内容范围与使用目的"
                                ></textarea>
                            </label>
                        </div>
                        <p class="muted small">
                            部门可见范围仍需添加部门 ACL；此处创建的知识库当前由内存适配器保存。
                        </p>
                        <button class="primary" :disabled="busy || !kbName.trim()">
                            {{ busy ? '正在创建…' : '创建知识库' }}
                        </button>
                    </form>
                    <section class="card">
                        <div class="section-heading">
                            <div class="search-input">
                                <span>⌕</span
                                ><input
                                    v-model="search"
                                    placeholder="搜索当前列表"
                                    aria-label="搜索知识库"
                                />
                            </div>
                            <button
                                class="secondary"
                                :disabled="busy"
                                @click="action(loadKnowledge)"
                            >
                                刷新列表
                            </button>
                        </div>
                        <p class="list-caption">
                            {{ visibleKnowledge.length }} 个知识库 ·
                            当前列表全量返回，未启用游标分页
                        </p>
                        <div v-if="!visibleKnowledge.length" class="empty">
                            <span>▤</span>
                            <h3>{{ knowledge.length ? '没有匹配结果' : '暂无可访问知识库' }}</h3>
                            <p>
                                {{
                                    knowledge.length
                                        ? '试试其他名称。'
                                        : '新建知识库，或向管理员申请访问权限。'
                                }}
                            </p>
                        </div>
                        <div v-else class="table-wrap">
                            <table>
                                <thead>
                                    <tr>
                                        <th>知识库</th>
                                        <th>可见范围</th>
                                        <th>状态</th>
                                        <th>操作</th>
                                    </tr>
                                </thead>
                                <tbody>
                                    <tr v-for="kb in visibleKnowledge" :key="kb.id">
                                        <td>
                                            <div class="table-name">
                                                <span class="kb-icon">▤</span>
                                                <div>
                                                    <strong>{{ kb.name }}</strong
                                                    ><small
                                                        >{{ kb.description || '暂无描述' }} · #{{
                                                            kb.id
                                                        }}</small
                                                    >
                                                </div>
                                            </div>
                                        </td>
                                        <td>
                                            <span class="pill neutral">{{
                                                labels[kb.defaultVisibility]
                                            }}</span>
                                        </td>
                                        <td><span class="status-active">● 可用</span></td>
                                        <td>
                                            <button class="text-button" @click="openAccess(kb.id)">
                                                管理授权 →
                                            </button>
                                        </td>
                                    </tr>
                                </tbody>
                            </table>
                        </div>
                    </section>
                </template>

                <template v-if="page === 'access'">
                    <section class="card form-card">
                        <div class="section-heading"><h2>选择知识库</h2></div>
                        <label class="select-kb"
                            >知识库<select
                                v-model="selectedKb"
                                :disabled="busy || !knowledge.length"
                                @change="action(loadGrants)"
                            >
                                <option value="" disabled>请选择</option>
                                <option v-for="kb in knowledge" :key="kb.id" :value="String(kb.id)">
                                    {{ kb.name }} · #{{ kb.id }}
                                </option>
                            </select></label
                        >
                        <p v-if="!knowledge.length" class="muted">
                            没有可管理的知识库，请先创建或申请权限。
                        </p>
                    </section>
                    <form v-if="selectedKb" class="card form-card" @submit.prevent="grant">
                        <div class="section-heading">
                            <h2>添加访问授权</h2>
                            <span class="pill neutral">{{ selected?.name }}</span>
                        </div>
                        <div class="form-grid">
                            <label
                                >授权范围<select v-model="scope">
                                    <option value="TENANT">当前租户</option>
                                    <option value="USER">指定用户</option>
                                    <option value="DEPARTMENT">指定部门</option>
                                </select></label
                            ><label v-if="scope !== 'TENANT'"
                                >{{ scope === 'USER' ? '用户 ID' : '部门 ID'
                                }}<input
                                    v-model="principalId"
                                    inputmode="numeric"
                                    required
                                    placeholder="主体必须属于当前租户"
                            /></label>
                        </div>
                        <button class="primary" :disabled="busy">添加授权</button>
                    </form>
                    <section v-if="selectedKb" class="card">
                        <div class="section-heading">
                            <h2>
                                现有授权 <span class="count">{{ grants.length }}</span>
                            </h2>
                            <button
                                class="text-button"
                                :disabled="busy"
                                @click="action(loadGrants)"
                            >
                                刷新
                            </button>
                        </div>
                        <div v-if="!grants.length" class="empty compact">
                            <span>◎</span>
                            <h3>尚无额外授权</h3>
                            <p>服务返回的 ACL 列表为空。</p>
                        </div>
                        <table v-else>
                            <thead>
                                <tr>
                                    <th>范围</th>
                                    <th>主体</th>
                                    <th>授权 ID</th>
                                    <th>创建人</th>
                                </tr>
                            </thead>
                            <tbody>
                                <tr v-for="entry in grants" :key="entry.id">
                                    <td>{{ labels[entry.scopeType] }}</td>
                                    <td>
                                        {{
                                            entry.principalUserId ??
                                            entry.principalDepartmentId ??
                                            '当前租户'
                                        }}
                                    </td>
                                    <td>#{{ entry.id }}</td>
                                    <td>#{{ entry.createdBy }}</td>
                                </tr>
                            </tbody>
                        </table>
                        <p class="panel-footnote">
                            当前接口支持添加和查询；撤销、编辑授权待后端接口实现。
                        </p>
                    </section>
                </template>

                <template v-if="page === 'upload'">
                    <section v-if="!documentEnabled" class="card empty feature-empty">
                        <span>↑</span>
                        <h2>文档上传尚未在当前环境启用</h2>
                        <p>
                            需要启用上传的 MySQL 开发环境，并验证登录成员与知识库的持久化权限。<br />当前知识库管理使用内存适配器，尚未与上传授权贯通。
                        </p>
                        <button class="secondary" @click="navigate('knowledge')">返回知识库</button>
                    </section>
                    <form v-else class="card form-card" @submit.prevent="upload">
                        <h2>上传文档</h2>
                        <div class="form-grid">
                            <label
                                >知识库<select v-model="selectedKb" required @change="changeUpload">
                                    <option value="" disabled>请选择</option>
                                    <option
                                        v-for="kb in knowledge"
                                        :key="kb.id"
                                        :value="String(kb.id)"
                                    >
                                        {{ kb.name }}
                                    </option>
                                </select></label
                            ><label
                                >文档标题（可选）<input
                                    v-model="title"
                                    maxlength="512"
                                    placeholder="留空使用文件名"
                                    @input="changeUpload"
                            /></label>
                        </div>
                        <label class="file-drop"
                            ><span>↑</span><strong>{{ file?.name || '选择需要上传的文档' }}</strong
                            ><small>PDF / DOCX / MD / TXT · 最大 20 MiB</small
                            ><input
                                ref="inputFile"
                                type="file"
                                accept=".pdf,.docx,.md,.txt"
                                @change="chooseFile" /></label
                        ><button
                            class="primary"
                            :disabled="busy || !file || !selectedKb || !!lastUpload"
                        >
                            {{ busy ? '正在上传…' : lastUpload ? '已受理' : '提交文档' }}
                        </button>
                        <p class="panel-footnote">
                            同一操作重试保留幂等键；文件、标题或知识库变更后生成新键。202
                            仅表示受理。
                        </p>
                        <div v-if="lastUpload" class="upload-result" role="status">
                            <strong>任务 #{{ lastUpload.task_id }} 已受理</strong>
                            <p>文档 #{{ lastUpload.document_id }}</p>
                            <button type="button" class="secondary" @click="openUploadedTask">
                                查询任务进度 →
                            </button>
                        </div>
                    </form>
                </template>

                <template v-if="page === 'tasks'">
                    <section v-if="!documentEnabled" class="card empty feature-empty">
                        <span>◷</span>
                        <h2>任务查询需要 MySQL 环境</h2>
                        <p>当前后端没有任务列表接口。启用后可使用上传返回的任务 ID 查询状态。</p>
                    </section>
                    <template v-else
                        ><form class="card form-card" @submit.prevent="queryTask">
                            <div class="section-heading">
                                <h2>查询任务</h2>
                                <span v-if="polling" class="connection">正在自动更新</span>
                            </div>
                            <div class="input-action">
                                <label class="grow"
                                    >任务 ID<input
                                        v-model="taskId"
                                        inputmode="numeric"
                                        required
                                        placeholder="输入上传返回的 task_id"
                                        @input="stopPolling" /></label
                                ><button class="primary" :disabled="busy">查询进度</button
                                ><button
                                    v-if="polling"
                                    type="button"
                                    class="secondary"
                                    @click="stopPolling"
                                >
                                    停止轮询
                                </button>
                            </div>
                        </form>
                        <section v-if="task" class="card form-card">
                            <div class="section-heading">
                                <h2>任务 #{{ task.task_id }}</h2>
                                <span class="pill" :class="{ danger: task.status === 'FAILED' }">{{
                                    statuses[task.status]
                                }}</span>
                            </div>
                            <div class="progress-track">
                                <div :style="{ width: `${task.progress}%` }"></div>
                            </div>
                            <p class="muted small">
                                {{ task.progress }}% · 事件序列 {{ task.sequence }}
                            </p>
                            <dl class="task-details">
                                <div>
                                    <dt>文档 ID</dt>
                                    <dd>{{ task.document_id }}</dd>
                                </div>
                                <div>
                                    <dt>知识库 ID</dt>
                                    <dd>{{ task.knowledge_base_id }}</dd>
                                </div>
                                <div>
                                    <dt>派发状态</dt>
                                    <dd>{{ task.dispatch_state }}</dd>
                                </div>
                                <div class="full-width">
                                    <dt>任务追踪 ID</dt>
                                    <dd>{{ task.request_id }}</dd>
                                </div>
                            </dl>
                            <p class="panel-footnote">
                                派发已确认不代表处理完成。当前返回没有失败详情、业务时间或重试次数；重试、取消和
                                SSE 尚未实现。
                            </p>
                        </section>
                        <section v-else class="card empty compact">
                            <span>◷</span>
                            <h3>输入任务 ID 开始查询</h3>
                            <p>只展示后端实际返回的单任务信息。</p>
                        </section></template
                    >
                </template>
            </main>
            <footer class="workspace-footer">
                <span>知序 · 有序沉淀，可信协作</span><span>Java API 1.2.1 · 当前功能切片</span>
            </footer>
        </div>
    </div>
</template>
