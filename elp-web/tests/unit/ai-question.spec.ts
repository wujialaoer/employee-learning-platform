import MockAdapter from 'axios-mock-adapter'
import ElementPlus from 'element-plus'
import { createApp, h, nextTick, reactive, ref } from 'vue'
import { createPinia } from 'pinia'
import { createMemoryHistory, createRouter } from 'vue-router'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import { askAiQuestion, type AiQuestionData } from '@/api/ai'
import { apiClient, clearCsrfToken, setCsrfToken } from '@/api/client'
import AiQuestionDrawer from '@/components/learning/AiQuestionDrawer.vue'
import CourseLearnView from '@/pages/courses/CourseLearnView.vue'

const mock = new MockAdapter(apiClient)
const AI_URL = '/courses/course-1/ai/questions'
const RESULT: AiQuestionData = {
  questionId: 'question-1',
  answer: '这是当前课程中的回答。',
  citations: [{
    chapterId: 'chapter-1',
    videoId: 'video-1',
    title: '第一章 核心概念',
    startSec: 120,
  }],
  degraded: false,
  disclaimer: 'AI 生成内容仅供参考',
}

function ok(data: unknown) {
  return { code: 'OK', message: 'success', data, requestId: 'req_ai' }
}

function deferredReply(): {
  promise: Promise<[number, Record<string, unknown>]>
  resolve: (reply: [number, Record<string, unknown>]) => void
} {
  let resolve!: (reply: [number, Record<string, unknown>]) => void
  const promise = new Promise<[number, Record<string, unknown>]>((done) => { resolve = done })
  return { promise, resolve }
}

class MemoryStorage implements Storage {
  private values = new Map<string, string>()
  get length(): number { return this.values.size }
  clear(): void { this.values.clear() }
  getItem(key: string): string | null { return this.values.get(key) ?? null }
  key(index: number): string | null { return [...this.values.keys()][index] ?? null }
  removeItem(key: string): void { this.values.delete(key) }
  setItem(key: string, value: string): void { this.values.set(key, value) }
}

interface DrawerState {
  open: boolean
  courseId: string
  courseTitle: string
}

let host: HTMLElement | null = null
let app: ReturnType<typeof createApp> | null = null
let router: ReturnType<typeof createRouter> | null = null
let drawerState: DrawerState

async function until(check: () => boolean, describeState: () => string): Promise<void> {
  await vi.waitFor(() => {
    if (!check()) throw new Error(describeState())
  }, { timeout: 3000, interval: 20 })
}

function mountDrawer(overrides: Partial<DrawerState> = {}): HTMLElement {
  drawerState = reactive({
    open: true,
    courseId: 'course-1',
    courseTitle: '课程一',
    ...overrides,
  })
  host = document.createElement('div')
  document.body.appendChild(host)
  app = createApp({
    render: () => h('div', [
      h('button', { class: 'test-open-drawer', onClick: () => { drawerState.open = true } }, '打开 AI 抽屉'),
      h(AiQuestionDrawer, {
        modelValue: drawerState.open,
        courseId: drawerState.courseId,
        courseTitle: drawerState.courseTitle,
        'onUpdate:modelValue': (value: boolean) => { drawerState.open = value },
      }),
    ]),
  })
  app.use(ElementPlus)
  app.mount(host)
  return host
}

function drawer(): HTMLElement | null {
  return document.body.querySelector<HTMLElement>('.el-drawer')
}

async function setQuestion(value: string): Promise<void> {
  await until(() => document.body.querySelector('#ai-question-input') !== null, () => document.body.textContent ?? '')
  const input = document.body.querySelector<HTMLTextAreaElement>('#ai-question-input')
  if (!input) throw new Error('missing question input')
  input.value = value
  input.dispatchEvent(new Event('input', { bubbles: true }))
  await nextTick()
}

function submitQuestion(): void {
  const form = document.body.querySelector<HTMLFormElement>('.ai-question-form')
  if (!form) throw new Error('missing question form')
  form.dispatchEvent(new Event('submit', { bubbles: true, cancelable: true }))
}

function courseDetail(courseId: string, sensitivity: 'NORMAL' | 'SENSITIVE', title: string) {
  return {
    course: {
      id: courseId,
      title,
      sensitivity,
      summary: '课程简介',
      category: { id: 'category-1', name: '技术' },
      lecturer: { id: 'lecturer-1', displayName: '讲师' },
      cover: { status: 'PLACEHOLDER', url: null },
      videoCount: 1,
      totalDurationSec: 600,
      learnerCount: 1,
      averageRating: null,
      ratingCount: 0,
      publishedAt: '2026-11-28T00:00:00Z',
    },
    learning: {
      status: 'IN_PROGRESS', completedVideoCount: 0, totalVideoCount: 1,
      lastLearnedAt: null, nextVideoId: `${courseId}-video-1`, action: 'CONTINUE',
    },
    chapters: [{
      id: `${courseId}-chapter-1`, title: '第一章', sortOrder: 1,
      videos: [{
        id: `${courseId}-video-1`, title: '视频一', durationSec: 600,
        sortOrder: 1, status: 'NOT_STARTED', lastPositionSec: 0,
      }],
    }],
    quiz: null,
    learningAssist: { status: sensitivity === 'SENSITIVE' ? 'DISABLED' : 'READY' },
    viewerCapabilities: { canLearn: true, canRate: true, canComment: true, canReplyComments: true, canTakeQuiz: false, canManageCourse: false },
  }
}

function learningSession(courseId: string) {
  return {
    sessionId: `${courseId}-session-1`,
    sessionKey: '11111111-1111-4111-8111-111111111111',
    nextSequence: 1,
    expiresAt: '2026-11-28T01:00:00Z',
    currentVideo: { id: `${courseId}-video-1`, chapterId: `${courseId}-chapter-1`, title: '视频一', durationSec: 600 },
    learning: { status: 'IN_PROGRESS', completedVideoCount: 0, totalVideoCount: 1 },
    playback: { completed: false, startMode: 'FROM_START', recommendedStartSec: 0, resumePositionSec: 0 },
  }
}

function videoProgress(courseId: string) {
  return {
    videoId: `${courseId}-video-1`,
    status: 'NOT_STARTED',
    positionSec: 0,
    durationSec: 600,
    validWatchedSec: 0,
    completed: false,
    lastSequence: 0,
    nextSequence: 1,
    progressVersion: 0,
    updatedAt: null,
  }
}

async function mountLearningPage(courseId: string, sensitivity: 'NORMAL' | 'SENSITIVE', title: string): Promise<HTMLElement> {
  host = document.createElement('div')
  document.body.appendChild(host)
  router = createRouter({
    history: createMemoryHistory(),
    routes: [
      { path: '/', component: { render: () => h('div') } },
      { path: '/courses/:courseId/learn', component: { render: () => h('div') } },
      { path: '/404', component: { render: () => h('div') } },
      { path: '/403', component: { render: () => h('div') } },
    ],
  })
  await router.push(`/courses/${courseId}/learn`)
  await router.isReady()
  app = createApp({
    render: () => h(CourseLearnView, null, {
      'learning-assist': () => h('section', { class: 'assist-placeholder' }, '学习辅助占位'),
    }),
  })
  app.use(ElementPlus)
  app.use(createPinia())
  app.use(router)
  app.mount(host)
  return host
}

beforeEach(() => {
  mock.reset()
  mock.resetHistory()
  mock.onGet(/\/courses\/[^/]+\/rating$/).reply(200, ok({
    summary: {
      averageRating: null,
      ratingCount: 0,
      ratingDistribution: Object.fromEntries(Array.from({ length: 10 }, (_, index) => [String(index + 1), 0])),
    },
    myRating: null,
  }))
  mock.onGet(/\/courses\/[^/]+\/comments$/).reply(200, ok({ items: [], total: 0, page: 1, pageSize: 20, totalPages: 0 }))
  setCsrfToken('test-csrf-token')
  Object.defineProperty(globalThis, 'sessionStorage', { configurable: true, value: new MemoryStorage() })
})

afterEach(() => {
  app?.unmount()
  host?.remove()
  app = null
  host = null
  router = null
  clearCsrfToken()
  vi.restoreAllMocks()
  document.body.innerHTML = ''
})

describe('AI question API', () => {
  it('posts a course-scoped question with CSRF and parses citations', async () => {
    mock.onPost(AI_URL).reply(200, ok(RESULT))
    await expect(askAiQuestion('course-1', { question: '核心概念是什么？' })).resolves.toEqual(RESULT)
    expect(mock.history.post).toHaveLength(1)
    expect(mock.history.post[0]?.url).toBe(AI_URL)
    expect(JSON.parse(String(mock.history.post[0]?.data))).toEqual({ question: '核心概念是什么？' })
    expect(mock.history.post[0]?.headers?.['X-CSRF-Token']).toBe('test-csrf-token')
  })

  it('rejects malformed citations instead of rendering an invalid response', async () => {
    mock.onPost(AI_URL).reply(200, ok({
      ...RESULT,
      citations: [{ chapterId: 'chapter-1', videoId: 'video-1', title: '第一章', startSec: -1 }],
    }))
    await expect(askAiQuestion('course-1', { question: '问题' })).rejects.toMatchObject({ code: 'INVALID_RESPONSE' })
  })
})

describe('AiQuestionDrawer', () => {
  it('uses a compact transparent drawer and closes when the left side is clicked', async () => {
    mountDrawer()
    await until(() => document.body.querySelector('#ai-question-input') !== null, () => document.body.textContent ?? '')
    const overlay = document.body.querySelector('.elp-transparent-modal')
    expect(overlay).not.toBeNull()
    expect(document.body.querySelector('.ai-suggestions')).toBeNull()
    expect(document.body.textContent).not.toContain('本章核心概念')
    expect(drawer()?.style.width).toBe('380px')
    overlay?.dispatchEvent(new MouseEvent('mousedown', { bubbles: true }))
    overlay?.dispatchEvent(new MouseEvent('mouseup', { bubbles: true }))
    overlay?.click()
    await nextTick()
    await until(() => drawerState.open === false, () => 'drawer did not close from left click')
  })

  it('shows success, citations and disclaimer while rendering all content as text', async () => {
    const payload = '<img src=x onerror="window.attacked=1">'
    mock.onPost(AI_URL).reply(200, ok({
      ...RESULT,
      answer: `<script>window.attacked=1</script>${payload}`,
      citations: [{ ...RESULT.citations[0], title: payload }],
    }))
    mountDrawer()
    await setQuestion(payload)
    submitQuestion()
    await until(() => document.body.querySelector('#ai-question-result') !== null, () => document.body.textContent ?? '')
    const result = document.body.querySelector('#ai-question-result')!
    expect(result.textContent).toContain(payload)
    expect(result.querySelector('.citation-list')?.textContent).toContain(payload)
    expect(result.textContent).toContain('chapter-1')
    expect(result.textContent).toContain('video-1')
    expect(result.textContent).toContain('02:00')
    expect(document.body.querySelector('#ai-question-result img')).toBeNull()
    expect(document.body.querySelector('#ai-question-result script')).toBeNull()
    expect(document.body.innerHTML).toContain('&lt;img')
    expect('attacked' in window).toBe(false)
    expect(document.body.querySelector<HTMLTextAreaElement>('#ai-question-input')?.value).toBe('')
    expect(JSON.parse(String(mock.history.post[0]?.data))).toEqual({ question: payload })
  })

  it('marks degraded answers and handles an empty citation list', async () => {
    mock.onPost(AI_URL).reply(200, ok({ ...RESULT, degraded: true, citations: [] }))
    mountDrawer()
    await setQuestion('没有命中 AI 的问题')
    submitQuestion()
    await until(() => document.body.textContent?.includes('降级回答') === true, () => document.body.textContent ?? '')
    expect(document.body.textContent).toContain('暂无可引用的课程来源')
    expect(document.body.textContent).toContain(RESULT.answer)
    expect(document.body.textContent).toContain(RESULT.disclaimer)
  })

  it('prevents duplicate submissions while a request is pending', async () => {
    const pending = deferredReply()
    mock.onPost(AI_URL).reply(() => pending.promise)
    mountDrawer()
    await setQuestion('请解释核心概念')
    submitQuestion()
    await until(() => document.body.textContent?.includes('正在生成回答') === true, () => document.body.textContent ?? '')
    submitQuestion()
    expect(mock.history.post).toHaveLength(1)
    expect(drawer()?.querySelector<HTMLButtonElement>('.ai-send-button')?.disabled).toBe(true)
    pending.resolve([200, ok(RESULT)])
    await until(() => document.body.querySelector('#ai-question-result') !== null, () => document.body.textContent ?? '')
    expect(document.body.textContent).toContain(RESULT.answer)
  })

  it.each([
    ['   ', '请输入问题'],
    ['题'.repeat(4001), '问题不能超过 4000 字'],
  ])('validates question input before calling the API', async (value, message) => {
    mountDrawer()
    await setQuestion(value)
    submitQuestion()
    await until(() => document.body.textContent?.includes(message) === true, () => document.body.textContent ?? '')
    expect(mock.history.post).toHaveLength(0)
  })

  it.each([
    [403, 'AI_ASSISTANCE_DISABLED', '本课程为敏感课程，已禁用 AI 辅助'],
    [503, 'AI_SERVICE_UNAVAILABLE', 'AI 服务暂时不可用，请稍后重试'],
    [429, 'RATE_LIMITED', '提问过于频繁，请稍后重试'],
  ] as const)('maps %s %s without leaking backend details', async (status, code, message) => {
    mock.onPost(AI_URL).reply(status, { code, message: 'internal-secret-detail', requestId: 'req_error' })
    const root = mountDrawer()
    await setQuestion('问题')
    submitQuestion()
    await until(() => document.body.textContent?.includes(message) === true, () => document.body.textContent ?? '')
    expect(document.body.textContent).not.toContain('internal-secret-detail')
    expect(document.body.querySelector('#ai-question-result')).toBeNull()
    if (code === 'AI_ASSISTANCE_DISABLED') {
      expect(document.body.querySelector<HTMLTextAreaElement>('#ai-question-input')?.disabled).toBe(true)
      expect(drawer()?.querySelector<HTMLButtonElement>('.ai-send-button')?.disabled).toBe(true)
      expect(drawer()?.querySelector('.ai-send-button')?.getAttribute('aria-label')).toBe('AI 辅助已禁用')
      drawer()?.querySelector<HTMLButtonElement>('.ai-close-button')?.click()
      await until(() => drawerState.open === false, () => 'drawer did not close')
      root.querySelector<HTMLButtonElement>('.test-open-drawer')?.click()
      await until(() => drawerState.open === true && document.body.querySelector('#ai-question-input') !== null, () => 'drawer did not reopen')
      expect(document.body.querySelector<HTMLTextAreaElement>('#ai-question-input')?.disabled).toBe(true)
      expect(mock.history.post).toHaveLength(1)
    }
  })

  it('shows a recoverable network error and permits manual retry', async () => {
    mock.onPost(AI_URL).networkError()
    mountDrawer()
    await setQuestion('网络恢复后重试')
    submitQuestion()
    await until(() => document.body.textContent?.includes('网络连接失败') === true, () => document.body.textContent ?? '')
    expect(document.body.querySelector('video')).toBeNull()
    mock.onPost(AI_URL).reply(200, ok(RESULT))
    submitQuestion()
    await until(() => document.body.querySelector('#ai-question-result') !== null, () => document.body.textContent ?? '')
    expect(mock.history.post).toHaveLength(2)
    expect(document.body.textContent).toContain(RESULT.answer)
  })

  it('clears the conversation on close and starts fresh when reopened', async () => {
    mock.onPost(AI_URL).reply(200, ok(RESULT))
    const root = mountDrawer()
    await setQuestion('关闭前的问题')
    submitQuestion()
    await until(() => document.body.querySelector('#ai-question-result') !== null, () => document.body.textContent ?? '')
    drawer()?.querySelector<HTMLButtonElement>('.ai-close-button')?.click()
    await until(() => drawerState.open === false, () => 'drawer did not close')
    expect(document.body.querySelector('#ai-question-result')).toBeNull()
    expect(document.body.querySelector<HTMLTextAreaElement>('#ai-question-input')?.value).toBe('')
    root.querySelector<HTMLButtonElement>('.test-open-drawer')?.click()
    await until(() => drawerState.open === true && document.body.querySelector('#ai-question-input') !== null, () => 'drawer did not reopen')
    expect(document.body.textContent).not.toContain(RESULT.answer)
    expect(mock.history.post).toHaveLength(1)
  })

  it('isolates course switches and ignores a late response from the previous course', async () => {
    const pending = deferredReply()
    mock.onPost(AI_URL).reply(() => pending.promise)
    mountDrawer()
    await setQuestion('课程一的问题')
    submitQuestion()
    await until(() => document.body.textContent?.includes('正在生成回答') === true, () => document.body.textContent ?? '')

    drawerState.courseId = 'course-2'
    drawerState.courseTitle = '课程二'
    await nextTick()
    expect(document.body.textContent).toContain('课程二 · 问答范围仅限当前课程')
    expect(document.body.querySelector<HTMLTextAreaElement>('#ai-question-input')?.value).toBe('')
    expect(document.body.textContent).not.toContain('正在生成回答')

    const secondResult = { ...RESULT, questionId: 'question-2', answer: '课程二的回答' }
    mock.onPost('/courses/course-2/ai/questions').reply(200, ok(secondResult))
    await setQuestion('课程二的问题')
    submitQuestion()
    await until(() => document.body.textContent?.includes('课程二的回答') === true, () => document.body.textContent ?? '')
    pending.resolve([200, ok({ ...RESULT, answer: '课程一的迟到回答' })])
    await Promise.resolve()
    await nextTick()
    expect(document.body.querySelector('#ai-question-result')?.textContent).toContain('课程二的回答')
    expect(document.body.querySelector('#ai-question-result')?.textContent).not.toContain('课程一的迟到回答')
    expect(mock.history.post.map((request) => request.url)).toEqual([AI_URL, '/courses/course-2/ai/questions'])
  })
})

describe('CourseLearnView AI entry', () => {
  it('keeps AI failures isolated from the player and removes the entry after switching to a sensitive course', async () => {
    const courseId = 'course-1'
    const sessionUrl = `/courses/${courseId}/learning-sessions`
    mock.onGet(`/courses/${courseId}`).reply(200, ok(courseDetail(courseId, 'NORMAL', '普通课程')))
    mock.onPost(sessionUrl).reply(200, ok(learningSession(courseId)))
    mock.onGet(`/courses/${courseId}/videos/${courseId}-video-1/progress`).reply(200, ok(videoProgress(courseId)))
    mock.onPost(AI_URL).reply(503, { code: 'AI_SERVICE_UNAVAILABLE', message: 'unavailable', requestId: 'req_503' })
    const root = await mountLearningPage(courseId, 'NORMAL', '普通课程')
    await until(() => root.querySelector('.ai-launcher') !== null, () => root.textContent ?? '')
    expect(root.querySelector('.ai-launcher')?.getAttribute('aria-label')).toBe('打开实时 AI 问答')
    await until(() => mock.history.get.some((request) => request.url.endsWith('/progress')), () => 'progress was not restored')
    const sessionRequestsBeforeAi = mock.history.post.filter((request) => request.url === sessionUrl).length
    expect(root.querySelector('.assist-placeholder')?.textContent).toBe('学习辅助占位')
    const video = root.querySelector('video')!
    const videoSource = video.getAttribute('src')
    expect(videoSource).toBe(`/api/v1/courses/${courseId}/videos/${courseId}-video-1/stream`)

    root.querySelector<HTMLButtonElement>('.ai-launcher')?.click()
    await until(() => document.body.querySelector('#ai-question-input') !== null, () => document.body.textContent ?? '')
    await setQuestion('AI 故障不应影响学习')
    submitQuestion()
    await until(() => document.body.textContent?.includes('AI 服务暂时不可用') === true, () => document.body.textContent ?? '')
    expect(root.querySelector('video')).toBe(video)
    expect(video.getAttribute('src')).toBe(videoSource)
    expect(router?.currentRoute.value.path).toBe(`/courses/${courseId}/learn`)
    expect(mock.history.post.filter((request) => request.url === sessionUrl)).toHaveLength(sessionRequestsBeforeAi)

    mock.onGet('/courses/course-2').reply(200, ok(courseDetail('course-2', 'SENSITIVE', '敏感课程')))
    mock.onPost('/courses/course-2/learning-sessions').reply(200, ok(learningSession('course-2')))
    mock.onGet('/courses/course-2/videos/course-2-video-1/progress').reply(200, ok(videoProgress('course-2')))
    await router?.push('/courses/course-2/learn')
    await until(() => root.textContent?.includes('敏感课程') === true, () => root.textContent ?? '')
    await until(() => document.body.querySelector('#ai-question-input') === null, () => 'AI drawer remained after course switch')
    expect(root.querySelector('.ai-launcher')).toBeNull()
    expect(document.body.textContent).not.toContain('AI 服务暂时不可用')
    expect(root.querySelector('video')?.getAttribute('src')).toContain('/courses/course-2/videos/course-2-video-1/stream')
  })

  it('does not render an AI entry or drawer for a sensitive course', async () => {
    mock.onGet('/courses/course-1').reply(200, ok(courseDetail('course-1', 'SENSITIVE', '敏感课程')))
    mock.onPost('/courses/course-1/learning-sessions').reply(200, ok(learningSession('course-1')))
    mock.onGet('/courses/course-1/videos/course-1-video-1/progress').reply(200, ok(videoProgress('course-1')))
    const root = await mountLearningPage('course-1', 'SENSITIVE', '敏感课程')
    await until(() => root.textContent?.includes('视频一') === true, () => root.textContent ?? '')
    expect(root.querySelector('.ai-launcher')).toBeNull()
    expect(document.body.querySelector('#ai-question-input')).toBeNull()
    expect(mock.history.post.some((request) => request.url.endsWith('/ai/questions'))).toBe(false)
  })
})
