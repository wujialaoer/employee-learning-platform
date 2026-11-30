import MockAdapter from 'axios-mock-adapter'
import { createApp, h } from 'vue'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import { apiClient } from '@/api/client'
import { getLearningAssist } from '@/api/learningAssist'
import type { LearningAssistStatus } from '@/api/learning-assist-types'
import LearningAssistPanel from '@/components/learning/LearningAssistPanel.vue'

const mock = new MockAdapter(apiClient)
const URL = '/courses/course-1/learning-assist'

let host: HTMLElement | null = null
let app: ReturnType<typeof createApp> | null = null

function mount(onSeek?: (videoId: string, startSec: number) => void): HTMLElement {
  host = document.createElement('div')
  document.body.appendChild(host)
  app = createApp({
    render: () => h(LearningAssistPanel, {
      courseId: 'course-1',
      onSeek,
    }),
  })
  app.mount(host)
  return host
}

async function until(check: () => boolean, describeState: () => string): Promise<void> {
  await vi.waitFor(
    () => {
      if (!check()) throw new Error(describeState())
    },
    { timeout: 3000, interval: 20 },
  )
}

beforeEach(() => {
  mock.reset()
  mock.resetHistory()
})

afterEach(() => {
  app?.unmount()
  host?.remove()
  app = null
  host = null
  document.body.innerHTML = ''
})

describe('LearningAssistPanel', () => {
  it.each([
    ['PENDING', '学习辅助待处理'],
    ['PROCESSING', '学习辅助处理中'],
    ['EMPTY', '本课程暂未配置学习辅助内容'],
    ['FAILED', '学习辅助生成失败'],
    ['DISABLED', '学习辅助已禁用'],
  ] as Array<[LearningAssistStatus, string]>)('renders %s state', async (status, label) => {
    mock.onGet(URL).reply(200, {
      code: 'OK',
      message: 'success',
      data: { courseId: 'course-1', status, summary: null, questions: [], disclaimer: null, generatedAt: null },
      requestId: 'req_assist',
    })
    const root = mount()
    await until(() => root.textContent?.includes(label) === true, () => root.textContent ?? '')
  })

  it('renders summary, questions, sources and disclaimer as text', async () => {
    const payload = '<img src=x onerror="window.attacked=1">'
    mock.onGet(URL).reply(200, {
      code: 'OK',
      message: 'success',
      data: {
        courseId: 'course-1',
        status: 'READY',
        summary: payload,
        questions: [{
          id: 'question-1',
          question: '问题',
          answer: '答案',
          source: { chapterId: 'chapter-1', videoId: 'video-1', title: '第一章' },
        }],
        disclaimer: 'AI 生成内容仅供参考',
        generatedAt: '2026-11-28T00:00:00Z',
      },
      requestId: 'req_assist',
    })
    const root = mount()
    await until(() => root.textContent?.includes('课程摘要') === true, () => root.textContent ?? '')
    expect(root.textContent).toContain(payload)
    expect(root.textContent).toContain('来源：第一章')
    expect(root.textContent).toContain('AI 生成内容仅供参考')
    expect(root.querySelector('img')).toBeNull()
  })

  it('renders timestamped sources and requests a video seek', async () => {
    const onSeek = vi.fn()
    mock.onGet(URL).reply(200, {
      code: 'OK',
      message: 'success',
      data: {
        courseId: 'course-1',
        status: 'READY',
        summary: '摘要',
        questions: [{
          id: 'question-1',
          question: '问题',
          answer: '答案',
          source: {
            chapterId: 'chapter-1',
            videoId: 'video-1',
            title: '第一章',
            startSec: 83.4,
            endSec: 95.2,
          },
        }],
        disclaimer: 'AI 生成内容仅供参考',
        generatedAt: '2026-11-28T00:00:00Z',
      },
      requestId: 'req_assist',
    })
    const root = mount(onSeek)
    await until(() => root.textContent?.includes('预置问答') === true, () => root.textContent ?? '')
    const tab = [...root.querySelectorAll<HTMLButtonElement>('button')]
      .find((item) => item.textContent?.trim() === '预置问答')
    tab?.click()
    await until(() => root.textContent?.includes('01:23–01:35') === true, () => root.textContent ?? '')
    root.querySelector<HTMLButtonElement>('.source-time')?.click()
    expect(onSeek).toHaveBeenCalledWith('video-1', 83.4)
  })

  it('loads through the course-scoped API', async () => {
    mock.onGet(URL).reply(200, {
      code: 'OK',
      message: 'success',
      data: { courseId: 'course-1', status: 'EMPTY', summary: null, questions: [], disclaimer: null, generatedAt: null },
      requestId: 'req_assist',
    })
    await expect(getLearningAssist('course-1')).resolves.toMatchObject({ status: 'EMPTY' })
  })
})
