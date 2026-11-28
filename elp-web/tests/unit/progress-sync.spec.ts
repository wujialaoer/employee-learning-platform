import MockAdapter from 'axios-mock-adapter'
import { createApp, defineComponent, h, reactive, computed, nextTick } from 'vue'
import { createMemoryHistory, createRouter } from 'vue-router'
import { createPinia, setActivePinia } from 'pinia'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import { ApiError, apiClient } from '@/api/client'
import { useProgressSync } from '@/composables/useProgressSync'
import { useUserStore } from '@/stores/user'
import { ProgressEventQueue } from '@/services/progressQueue'
import { clearProgressQueue, loadProgressQueue, storeProgressQueue } from '@/storage/progressQueue'
import type { QueuedProgressEvent } from '@/storage/progressQueue'
import type { VideoProgressSaveData } from '@/api/progress-types'

const mock = new MockAdapter(apiClient)
let mountedApp: ReturnType<typeof createApp> | null = null

class MemoryStorage implements Storage {
  private values = new Map<string, string>()
  get length(): number { return this.values.size }
  clear(): void { this.values.clear() }
  getItem(key: string): string | null { return this.values.get(key) ?? null }
  key(index: number): string | null { return [...this.values.keys()][index] ?? null }
  removeItem(key: string): void { this.values.delete(key) }
  setItem(key: string, value: string): void { this.values.set(key, value) }
}

function queued(sequence = 1, eventId = 'event-1', videoId = 'video-1'): QueuedProgressEvent {
  return {
    courseId: 'course-1', videoId, queuedAt: '2026-11-28T00:00:00.000Z',
    payload: {
      sessionId: 'session-1', eventId, sequence, positionSec: sequence * 10,
      watchedDeltaSec: 10, clientOccurredAt: '2026-11-28T00:00:00.000Z',
    },
  }
}

function saved(sequence = 1): VideoProgressSaveData {
  return {
    videoId: 'video-1', status: 'IN_PROGRESS', positionSec: sequence * 10, durationSec: 600,
    validWatchedSec: sequence * 10, completed: false, lastSequence: sequence, nextSequence: sequence + 1,
    progressVersion: sequence, updatedAt: '2026-11-28T00:00:01Z', processingResult: 'APPLIED',
  }
}

beforeEach(() => {
  mock.reset()
  mock.resetHistory()
  Object.defineProperty(globalThis, 'sessionStorage', { configurable: true, value: new MemoryStorage() })
})

afterEach(() => {
  mountedApp?.unmount()
  mountedApp = null
})

describe('progress event queue', () => {
  it('keeps offline events by user and retries the same eventId after a network failure', async () => {
    const sender = vi.fn().mockRejectedValueOnce(new Error('offline')).mockResolvedValueOnce(saved())
    const queue = new ProgressEventQueue('user-a', sender)
    queue.enqueue(queued())
    const first = await queue.flush()
    expect(first.get('event-1')?.ok).toBe(false)
    expect(loadProgressQueue('user-a')).toHaveLength(1)
    expect(loadProgressQueue('user-b')).toHaveLength(0)
    const second = await queue.flush()
    expect(second.get('event-1')?.ok).toBe(true)
    expect(sender.mock.calls[0]?.[2].eventId).toBe('event-1')
    expect(sender.mock.calls[1]?.[2].eventId).toBe('event-1')
    expect(loadProgressQueue('user-a')).toHaveLength(0)
  })

  it('queries nextSequence and replays the same eventId on sequence conflict', async () => {
    const sender = vi.fn()
      .mockRejectedValueOnce(new ApiError('ahead', 'SEQUENCE_CONFLICT'))
      .mockResolvedValueOnce(saved(4))
    const queryProgress = vi.fn().mockResolvedValue({ nextSequence: 4 })
    const queue = new ProgressEventQueue('user-a', sender)
    queue.enqueue(queued())
    const result = await queue.flush({ queryProgress })
    expect(result.get('event-1')?.ok).toBe(true)
    expect(queryProgress).toHaveBeenCalledWith('course-1', 'video-1')
    expect(sender.mock.calls[0]?.[2].sequence).toBe(1)
    expect(sender.mock.calls[1]?.[2].sequence).toBe(4)
    expect(sender.mock.calls[1]?.[2].eventId).toBe('event-1')
  })

  it('stops after one conflict retry instead of looping forever', async () => {
    const sender = vi.fn().mockRejectedValue(new ApiError('ahead', 'SEQUENCE_CONFLICT'))
    const queue = new ProgressEventQueue('user-a', sender)
    queue.enqueue(queued())
    const result = await queue.flush({ queryProgress: vi.fn().mockResolvedValue({ nextSequence: 4 }) })
    expect(result.get('event-1')?.ok).toBe(false)
    expect(sender).toHaveBeenCalledTimes(2)
    expect(loadProgressQueue('user-a')).toHaveLength(1)
  })

  it('restores a superseded session without resetting the global sequence', async () => {
    const sender = vi.fn()
      .mockRejectedValueOnce(new ApiError('old session', 'SESSION_SUPERSEDED'))
      .mockResolvedValueOnce(saved(7))
    const resumeSession = vi.fn().mockResolvedValue({ sessionId: 'session-2', nextSequence: 7 })
    const queue = new ProgressEventQueue('user-a', sender)
    queue.enqueue(queued())
    const result = await queue.flush({ resumeSession })
    expect(result.get('event-1')?.ok).toBe(true)
    expect(resumeSession).toHaveBeenCalledWith('course-1', 'video-1')
    expect(sender.mock.calls[1]?.[2]).toMatchObject({ sessionId: 'session-2', sequence: 7, eventId: 'event-1' })
  })

  it('refreshes the in-memory session CSRF before replaying a progress event', async () => {
    const sender = vi.fn()
      .mockRejectedValueOnce(new ApiError('csrf', 'CSRF_TOKEN_INVALID'))
      .mockResolvedValueOnce(saved())
    const refreshCsrf = vi.fn().mockResolvedValue(true)
    const queue = new ProgressEventQueue('user-a', sender)
    queue.enqueue(queued())
    const result = await queue.flush({ refreshCsrf })
    expect(result.get('event-1')?.ok).toBe(true)
    expect(refreshCsrf).toHaveBeenCalledTimes(1)
    expect(sender.mock.calls[1]?.[2].eventId).toBe('event-1')
  })

  it('sends each video sequence in order and clears only the owning user queue', async () => {
    const sender = vi.fn().mockImplementation(async (_course, _video, payload) => saved(payload.sequence))
    const queue = new ProgressEventQueue('user-a', sender)
    queue.enqueue(queued(2, 'event-2'))
    queue.enqueue(queued(1, 'event-1'))
    const result = await queue.flush()
    expect([...result.values()].every((item) => item.ok)).toBe(true)
    expect(sender.mock.calls.map((call) => call[2].sequence)).toEqual([1, 2])
    clearProgressQueue('user-a')
    expect(loadProgressQueue('user-a')).toEqual([])
  })

  it('freezes an uncertain eventId and sends later watch time as a new event', async () => {
    const pinia = createPinia()
    setActivePinia(pinia)
    useUserStore().setSession({
      user: {
        id: 'user-a', username: 'employee', displayName: '学员', roles: [], permissions: [],
        mustChangePassword: false, version: 0, homePath: '/employee/dashboard',
      },
      csrfToken: 'csrf-token',
    })
    const router = createRouter({ history: createMemoryHistory(), routes: [{ path: '/', component: { render: () => h('div') } }] })
    await router.push('/')
    const state = reactive({
      courseId: 'course-1', videoId: 'video-1', sessionId: 'session-1', nextSequence: 1,
      sample: { positionSec: 0, watchedDeltaSec: 0 },
      onProgress: vi.fn((snapshot: { nextSequence: number }) => { state.nextSequence = snapshot.nextSequence }),
      onMessage: vi.fn(),
    })
    let sync: ReturnType<typeof useProgressSync> | null = null
    const Host = defineComponent({
      setup() {
        sync = useProgressSync(computed(() => state))
        return () => h('div')
      },
    })
    mountedApp = createApp(Host)
    mountedApp.use(pinia)
    mountedApp.use(router)
    Object.defineProperty(navigator, 'onLine', { configurable: true, value: false })
    const host = document.createElement('div')
    document.body.appendChild(host)
    mountedApp.mount(host)
    await vi.waitFor(() => expect(sync!.status.value).not.toBe('SAVING'))
    mock.onPut('/courses/course-1/videos/video-1/progress').networkErrorOnce()
    mock.onPut('/courses/course-1/videos/video-1/progress').reply((config) => {
      const payload = JSON.parse(String(config.data))
      return [200, {
        code: 'OK', message: 'success', data: saved(payload.sequence), requestId: 'req_dynamic',
      }]
    })
    sync!.report({ positionSec: 10, watchedDeltaSec: 10 })
    await sync!.save('pause')
    sync!.report({ positionSec: 15, watchedDeltaSec: 5 })
    await sync!.save('periodic')
    await vi.waitFor(() => expect(mock.history.put).toHaveLength(3))
    const payloads = mock.history.put.map((request) => JSON.parse(String(request.data)))
    expect(payloads[0].eventId).toBe(payloads[1].eventId)
    expect(payloads[0].watchedDeltaSec).toBe(10)
    expect(payloads[1].watchedDeltaSec).toBe(10)
    expect(payloads[2].eventId).not.toBe(payloads[0].eventId)
    expect(payloads[2].watchedDeltaSec).toBe(5)
    expect(payloads.map((payload) => payload.sequence)).toEqual([1, 1, 2])
    expect(loadProgressQueue('user-a')).toEqual([])
    storeProgressQueue('user-a', [queued()])
    sessionStorage.setItem('elp:learning:sessionKey', 'old-user-session')
    useUserStore().clearSession()
    await nextTick()
    expect(loadProgressQueue('user-a')).toEqual([])
    expect(sessionStorage.getItem('elp:learning:sessionKey')).toBeNull()
    host.remove()
    Object.defineProperty(navigator, 'onLine', { configurable: true, value: true })
  })
})

describe('composable csrf recovery (D-045 High-2)', () => {
  it('recovers the session csrf through the real composable hook and replays the event', async () => {
    const pinia = createPinia()
    setActivePinia(pinia)
    const store = useUserStore()
    store.setSession({
      user: {
        id: 'user-a', username: 'employee', displayName: '学员', roles: [], permissions: [],
        mustChangePassword: false, version: 1, homePath: '/employee/dashboard',
      },
      csrfToken: 'stale-token',
    })
    const router = createRouter({
      history: createMemoryHistory(),
      routes: [{ path: '/', component: { render: () => h('div') } }],
    })
    await router.push('/')
    const state = reactive({
      courseId: 'course-1', videoId: 'video-1', sessionId: 'session-1', nextSequence: 1,
      sample: { positionSec: 0, watchedDeltaSec: 0 },
      onProgress: vi.fn(),
      onMessage: vi.fn(),
    })
    let sync: ReturnType<typeof useProgressSync> | null = null
    const Host = defineComponent({
      setup() {
        sync = useProgressSync(computed(() => state))
        return () => h('div')
      },
    })
    mountedApp = createApp(Host)
    mountedApp.use(pinia)
    mountedApp.use(router)
    // 与既有用例一致：挂载前置离线，跳过 mount 时的空 retry（会把状态置为 SAVING）。
    Object.defineProperty(navigator, 'onLine', { configurable: true, value: false })
    const host = document.createElement('div')
    document.body.appendChild(host)
    mountedApp.mount(host)

    // /users/me 未登录路径不会触发（会话仍在）；直接返回新的会话绑定令牌。
    mock.onGet('/users/me').reply(200, {
      code: 'OK', message: 'success',
      data: {
        id: 'user-a', username: 'employee', displayName: '学员', roles: [], permissions: [],
        mustChangePassword: false, version: 1, homePath: '/employee/dashboard',
        status: 'ENABLED', csrfToken: 'recovered-token',
        sessionExpiresAt: '2026-11-29T00:00:00Z',
      },
      requestId: 'req_me',
    })
    let putCalls = 0
    mock.onPut('/courses/course-1/videos/video-1/progress').reply((config) => {
      void config
      putCalls += 1
      if (putCalls === 1) {
        return [403, { code: 'CSRF_TOKEN_INVALID', message: 'invalid', data: null, errors: [], requestId: 'r1' }]
      }
      return [200, { code: 'OK', message: 'success', data: saved(1), requestId: 'r2' }]
    })

    sync!.report({ positionSec: 10, watchedDeltaSec: 10 })
    await sync!.save('periodic')
    await vi.waitFor(() => expect(sync!.status.value).toBe('SYNCED'))
    expect(putCalls).toBe(2)
    expect(store.csrfToken).toBe('recovered-token')
    expect(loadProgressQueue('user-a')).toEqual([])
    host.remove()
    Object.defineProperty(navigator, 'onLine', { configurable: true, value: true })
  })
})
