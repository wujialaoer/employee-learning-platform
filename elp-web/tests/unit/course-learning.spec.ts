import MockAdapter from 'axios-mock-adapter'
import ElementPlus from 'element-plus'
import { createApp, defineComponent, h, nextTick, onMounted } from 'vue'
import { createPinia } from 'pinia'
import { createMemoryHistory, createRouter } from 'vue-router'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import { apiClient } from '@/api/client'
import CourseLearnView from '@/pages/courses/CourseLearnView.vue'
import VideoPlayer from '@/components/learning/VideoPlayer.vue'
import { createLearningSessionKey, loadLearningSessionKey } from '@/api/learning/session'

const mock = new MockAdapter(apiClient)
const COURSE_ID = 'course-1'
const DETAIL_URL = `/courses/${COURSE_ID}`
const SESSION_URL = `/courses/${COURSE_ID}/learning-sessions`
const DETAIL = {
  course: {
    id: COURSE_ID, title: '学习课程', sensitivity: 'NORMAL', summary: '简介',
    category: { id: 'category-1', name: '技术' }, lecturer: { id: 'lecturer-1', displayName: '讲师' },
    cover: { status: 'PLACEHOLDER', url: null }, videoCount: 2, totalDurationSec: 1200,
    learnerCount: 3, averageRating: null, ratingCount: 0, publishedAt: '2026-11-28T00:00:00Z',
  },
  learning: {
    status: 'IN_PROGRESS', completedVideoCount: 1, totalVideoCount: 2,
    lastLearnedAt: '2026-11-28T00:00:00Z', nextVideoId: 'video-1', action: 'CONTINUE',
  },
  chapters: [
    {
      id: 'chapter-1', title: '第一章', sortOrder: 1,
      videos: [
        { id: 'video-1', title: '视频一', durationSec: 600, sortOrder: 1, status: 'IN_PROGRESS', lastPositionSec: 123 },
        { id: 'video-2', title: '视频二', durationSec: 600, sortOrder: 2, status: 'COMPLETED', lastPositionSec: 300 },
      ],
    },
  ],
  quiz: null,
  learningAssist: { status: 'READY' },
  viewerCapabilities: { canLearn: true, canRate: true, canComment: true, canReplyComments: true, canTakeQuiz: false, canManageCourse: false },
}
const SESSION = {
  sessionId: 'session-1', sessionKey: '11111111-1111-4111-8111-111111111111', nextSequence: 5,
  expiresAt: '2026-11-28T01:00:00Z',
  currentVideo: { id: 'video-1', chapterId: 'chapter-1', title: '视频一', durationSec: 600 },
  learning: { status: 'IN_PROGRESS', completedVideoCount: 1, totalVideoCount: 2 },
  playback: { completed: false, startMode: 'RESUME', recommendedStartSec: 123, resumePositionSec: 123 },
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

let host: HTMLElement | null = null
let app: ReturnType<typeof createApp> | null = null
let router: ReturnType<typeof createRouter> | null = null

function ok(data: unknown) {
  return { code: 'OK', message: 'success', data, requestId: 'req_learning' }
}

async function mount(
  component: unknown,
  path = `/courses/${COURSE_ID}/learn`,
  bridge?: { report: ReturnType<typeof vi.fn>; save: ReturnType<typeof vi.fn>; setVideo: ReturnType<typeof vi.fn>; retry: ReturnType<typeof vi.fn> },
  props: Record<string, unknown> = {},
): Promise<HTMLElement> {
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
  await router.push(path)
  await router.isReady()
  const BridgeHost = defineComponent({
    setup(_, { emit }) {
      onMounted(() => emit('ready', bridge))
      return () => h('div')
    },
  })
  const slots = bridge ? {
    'progress-sync': (context: { onReady?: (value: unknown) => void }) => h(BridgeHost, { onReady: context.onReady }),
  } : undefined
  app = createApp({ render: () => h(component as never, props, slots) })
  app.use(ElementPlus)
  app.use(createPinia())
  app.use(router)
  app.mount(host)
  return host
}

async function until(check: () => boolean, describeState: () => string): Promise<void> {
  await vi.waitFor(() => {
    if (!check()) throw new Error(describeState())
  }, { timeout: 3000, interval: 20 })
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
  Object.defineProperty(globalThis, 'sessionStorage', { configurable: true, value: new MemoryStorage() })
})

afterEach(() => {
  app?.unmount()
  host?.remove()
  app = null
  host = null
  router = null
  vi.restoreAllMocks()
  document.body.innerHTML = ''
})

describe('course learning page and player', () => {
  it('restores the session position, uses the private stream and shows counts without percentages', async () => {
    mock.onGet(DETAIL_URL).reply(200, ok(DETAIL))
    mock.onPost(SESSION_URL).reply(200, ok(SESSION))
    const root = await mount(CourseLearnView)
    await until(() => root.textContent?.includes('视频一') === true, () => root.textContent ?? '')
    expect(root.querySelectorAll('.page-heading')).toHaveLength(1)
    expect(root.querySelector('.player-shell')).not.toBeNull()
    expect(root.querySelector('.learning-side-panel')).not.toBeNull()
    expect(root.querySelector('.ai-launcher')).not.toBeNull()
    const video = root.querySelector('video')!
    expect(video.getAttribute('src')).toBe(`/api/v1/courses/${COURSE_ID}/videos/video-1/stream`)
    expect(video.getAttribute('aria-label')).toBe('学习视频：视频一')
    Object.defineProperty(video, 'duration', { configurable: true, value: 600 })
    video.dispatchEvent(new Event('loadedmetadata'))
    expect(video.currentTime).toBe(123)
    expect(root.textContent).toContain('已完成视频 1 / 有效视频 2')
    expect(root.textContent).not.toContain('课程测验（选做）')
    expect(root.textContent?.toLowerCase()).not.toContain('progresspercent')
    expect(root.textContent?.toLowerCase()).not.toContain('completionrate')
    const request = JSON.parse(String(mock.history.post[0]?.data))
    expect(request.videoId).toBe('video-1')
    expect(request.sessionKey).toBe(loadLearningSessionKey())
  })

  it('applies server progress for the active video without exposing percentages', async () => {
    mock.onGet(DETAIL_URL).reply(200, ok(DETAIL))
    mock.onPost(SESSION_URL).reply(200, ok(SESSION))
    mock.onGet(`/courses/${COURSE_ID}/videos/video-1/progress`).reply(200, ok({
      videoId: 'video-1', status: 'COMPLETED', positionSec: 600, durationSec: 600,
      validWatchedSec: 600, completed: true, lastSequence: 8, nextSequence: 9,
      progressVersion: 1, updatedAt: '2026-11-28T00:00:00Z',
    }))
    const root = await mount(CourseLearnView)
    await until(
      () => root.textContent?.includes('已完成视频 2 / 有效视频 2') === true,
      () => root.textContent ?? '',
    )
    expect(mock.history.get.some((request) => request.url === `/courses/${COURSE_ID}/videos/video-1/progress`)).toBe(true)
    expect(root.textContent?.toLowerCase()).not.toContain('progresspercent')
    expect(root.textContent?.toLowerCase()).not.toContain('completionrate')
  })

  it('shows the optional quiz entry under the player even for a sensitive course', async () => {
    mock.onGet(DETAIL_URL).reply(200, ok({
      ...DETAIL,
      course: { ...DETAIL.course, sensitivity: 'SENSITIVE' },
      quiz: { title: '课程测验', questionCount: 2, totalScore: 20 },
      learningAssist: { status: 'DISABLED' },
      viewerCapabilities: { ...DETAIL.viewerCapabilities, canTakeQuiz: true },
    }))
    mock.onPost(SESSION_URL).reply(200, ok(SESSION))
    const root = await mount(CourseLearnView)
    await until(() => root.textContent?.includes('视频一') === true, () => root.textContent ?? '')
    expect(root.textContent).toContain('课程测验（选做）')
    expect(root.textContent).toContain('不影响视频学习和进度保存')
    expect(root.textContent).not.toContain('实时 AI 问答')
    expect(root.textContent).not.toContain('AI 学习')
    expect(root.querySelector('.assist-panel-slot')).toBeNull()
    expect(root.querySelector('video')?.getAttribute('src')).toContain('/stream')
  })

  it('retries learning session creation after a failed page load', async () => {
    mock.onGet(DETAIL_URL).reply(200, ok(DETAIL))
    mock.onPost(SESSION_URL).networkErrorOnce()
    mock.onPost(SESSION_URL).reply(200, ok(SESSION))
    const root = await mount(CourseLearnView)
    await until(() => root.textContent?.includes('重试加载') === true, () => root.textContent ?? '')

    const retry = [...root.querySelectorAll('button')].find((button) => button.textContent?.includes('重试加载'))
    retry?.click()
    await until(() => root.querySelector('video') !== null, () => root.textContent ?? '')
    expect(mock.history.post.length).toBeGreaterThanOrEqual(2)
  })

  it('starts completed videos from zero and can explicitly continue the last position', async () => {
    const completedSession = {
      ...SESSION,
      currentVideo: { ...SESSION.currentVideo, id: 'video-2', title: '视频二' },
      playback: { completed: true, startMode: 'FROM_START', recommendedStartSec: 0, resumePositionSec: 300 },
    }
    mock.onGet(DETAIL_URL).reply(200, ok({ ...DETAIL, learning: { ...DETAIL.learning, nextVideoId: 'video-2' } }))
    mock.onPost(SESSION_URL).reply(200, ok(completedSession))
    const root = await mount(CourseLearnView)
    await until(() => root.textContent?.includes('视频二') === true, () => root.textContent ?? '')
    let video = root.querySelector('video')!
    Object.defineProperty(video, 'duration', { configurable: true, value: 600 })
    video.dispatchEvent(new Event('loadedmetadata'))
    expect(video.currentTime).toBe(0)
    const continueButton = [...root.querySelectorAll('button')].find((button) => button.textContent?.includes('继续上次位置'))
    expect(continueButton).toBeDefined()
    continueButton?.click()
    await nextTick()
    video = root.querySelector('video')!
    Object.defineProperty(video, 'duration', { configurable: true, value: 600 })
    video.dispatchEvent(new Event('loadedmetadata'))
    expect(video.currentTime).toBe(300)
    expect(video.getAttribute('src')).toContain('/video-2/stream')
  })

  it('saves the old video before switching and isolates the new video context', async () => {
    mock.onGet(DETAIL_URL).reply(200, ok(DETAIL))
    mock.onPost(SESSION_URL).reply(200, ok(SESSION))
    const bridge = { report: vi.fn(), save: vi.fn().mockResolvedValue(undefined), setVideo: vi.fn().mockResolvedValue(undefined), retry: vi.fn() }
    const root = await mount(CourseLearnView, `/courses/${COURSE_ID}/learn`, bridge)
    await until(() => root.textContent?.includes('视频一') === true, () => root.textContent ?? '')
    await until(() => bridge.setVideo.mock.calls.some(([id]) => id === 'video-1'), () => `bridge not registered: ${bridge.setVideo.mock.calls.length}`)
    const second = [...root.querySelectorAll('button')].find((button) => button.textContent?.includes('视频二'))
    second?.click()
    await until(() => bridge.save.mock.calls.some(([reason]) => reason === 'switch'), () => 'old video was not saved')
    await until(() => bridge.setVideo.mock.calls.some(([id]) => id === 'video-2'), () => 'new video was not activated')
    const saveIndex = bridge.save.mock.calls.findIndex(([reason]) => reason === 'switch')
    const setVideoIndex = bridge.setVideo.mock.calls.findIndex(([id]) => id === 'video-2')
    expect(bridge.save.mock.invocationCallOrder[saveIndex]).toBeLessThan(bridge.setVideo.mock.invocationCallOrder[setVideoIndex])
    expect(root.querySelector('video')?.getAttribute('src')).toContain('/video-2/stream')
    expect(bridge.report.mock.calls.some(([sample]) => sample.videoId === 'video-2')).toBe(false)
    await until(() => router?.currentRoute.value.query.video === 'video-2', () => 'query not updated')
  })

  it('routes hidden courses to 404 and denied learning capability to 403', async () => {
    mock.onGet(DETAIL_URL).replyOnce(404, { code: 'COURSE_NOT_FOUND', message: 'hidden', requestId: 'req_404' })
    const root = await mount(CourseLearnView)
    await until(() => router?.currentRoute.value.path === '/404', () => root.textContent ?? '')
    app?.unmount()
    host?.remove()
    mock.onGet(DETAIL_URL).reply(200, ok({ ...DETAIL, viewerCapabilities: { ...DETAIL.viewerCapabilities, canLearn: false } }))
    await mount(CourseLearnView)
    await until(() => router?.currentRoute.value.path === '/403', () => root.textContent ?? '')
  })

  it('emits forward watch deltas, saves on seek and supports keyboard playback controls', async () => {
    const play = vi.fn().mockResolvedValue(undefined)
    const pause = vi.fn()
    const sample = vi.fn()
    const save = vi.fn()
    const root = await mount(VideoPlayer, '/', undefined, {
      courseId: COURSE_ID,
      video: DETAIL.chapters[0].videos[0],
      initialPositionSec: 100,
      onSample: sample,
      onSave: save,
    })
    const video = root.querySelector('video')!
    Object.defineProperty(video, 'duration', { configurable: true, value: 600 })
    Object.defineProperty(video, 'paused', { configurable: true, writable: true, value: true })
    video.play = play
    video.pause = pause
    video.dispatchEvent(new Event('loadedmetadata'))
    expect(video.currentTime).toBe(100)
    video.currentTime = 110
    video.dispatchEvent(new Event('timeupdate'))
    expect(sample).toHaveBeenLastCalledWith({ videoId: 'video-1', positionSec: 110, watchedDeltaSec: 10 })
    video.currentTime = 200
    video.dispatchEvent(new Event('seeking'))
    expect(sample).toHaveBeenLastCalledWith({ videoId: 'video-1', positionSec: 200, watchedDeltaSec: 0 })
    expect(save).toHaveBeenCalledWith('seek')
    video.dispatchEvent(new KeyboardEvent('keydown', { key: ' ', bubbles: true, cancelable: true }))
    await vi.waitFor(() => expect(play).toHaveBeenCalledTimes(1))
    expect(root.textContent).toContain('空格/K')
  })

  it('clamps fractional browser overrun to the authoritative video duration', async () => {
    const sample = vi.fn()
    const root = await mount(VideoPlayer, '/', undefined, {
      courseId: COURSE_ID,
      video: { ...DETAIL.chapters[0].videos[0], durationSec: 600 },
      initialPositionSec: 0,
      onSample: sample,
      onSave: vi.fn(),
    })
    const video = root.querySelector('video')!
    Object.defineProperty(video, 'duration', { configurable: true, value: 600.8 })
    video.currentTime = 600.8
    video.dispatchEvent(new Event('timeupdate'))

    expect(sample).toHaveBeenLastCalledWith({
      videoId: 'video-1', positionSec: 600, watchedDeltaSec: 600,
    })
  })

  it('keeps a stable session key in sessionStorage', () => {
    const first = createLearningSessionKey()
    const second = createLearningSessionKey()
    expect(first).toBe(second)
    expect(loadLearningSessionKey()).toBe(first)
  })
})
