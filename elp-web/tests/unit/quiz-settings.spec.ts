import MockAdapter from 'axios-mock-adapter'
import ElementPlus from 'element-plus'
import { createApp, h, nextTick } from 'vue'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import { apiClient } from '@/api/client'
import type { CourseDetailData } from '@/api/management/types'
import QuizSettingsTab from '@/components/quiz/QuizSettingsTab.vue'

const mock = new MockAdapter(apiClient)
const COURSE_ID = 'course-1'
const QUIZ_URL = `/management/courses/${COURSE_ID}/quiz`
const QUESTIONS_URL = `${QUIZ_URL}/questions`
const QUESTION_URL = `${QUESTIONS_URL}/question-1`

const COURSE: CourseDetailData = {
  id: COURSE_ID,
  title: '示例课程',
  categoryId: 'category-1',
  category: { id: 'category-1', name: '技术', enabled: true },
  summary: '课程简介',
  sensitivity: 'NORMAL',
  lecturer: { id: 'lecturer-1', displayName: '讲师' },
  status: 'PUBLISHED',
  version: 2,
  rejectionReason: null,
  cover: { status: 'PLACEHOLDER', url: null },
  chapters: [],
  videos: [],
  learningAssist: { status: 'READY' },
  quiz: null,
  capabilities: { canEdit: false, canSubmit: false, canPreview: true, canViewStats: true, canManageQuiz: true },
  submittedAt: '2026-11-20T00:00:00Z',
  reviewedAt: '2026-11-21T00:00:00Z',
  createdAt: '2026-11-01T00:00:00Z',
  updatedAt: '2026-11-21T00:00:00Z',
}

const QUESTION = {
  id: 'question-1',
  type: 'SINGLE_CHOICE',
  stem: '<img src=x onerror="window.attacked=1">',
  score: 10,
  sortOrder: 1,
  version: 4,
  options: [
    { id: 'option-a', text: '选项 A', correct: false, sortOrder: 1 },
    { id: 'option-b', text: '选项 B', correct: true, sortOrder: 2 },
  ],
}

const QUIZ = {
  id: 'quiz-1',
  courseId: COURSE_ID,
  enabled: true,
  title: '课程测验',
  description: '测验说明',
  version: 2,
  questionCount: 1,
  totalScore: 10,
  questions: [QUESTION],
}

function ok(data: unknown) {
  return { code: 'OK', message: 'success', data, requestId: 'req_quiz_settings' }
}

function failure(code: string, message = '请求失败') {
  return { code, message, data: null, requestId: 'req_quiz_settings_error' }
}

let host: HTMLElement | null = null
let app: ReturnType<typeof createApp> | null = null

function mount(course = COURSE): HTMLElement {
  host = document.createElement('div')
  document.body.appendChild(host)
  app = createApp({ render: () => h(QuizSettingsTab, { course }) })
  app.use(ElementPlus)
  app.mount(host)
  return host
}

async function until(check: () => boolean, describeState: () => string): Promise<void> {
  await vi.waitFor(() => {
    if (!check()) throw new Error(describeState())
  }, { timeout: 4000, interval: 20 })
}

function button(text: string, root: ParentNode = host ?? document): HTMLButtonElement {
  const node = [...root.querySelectorAll('button')].find((item) => item.textContent?.trim() === text)
  if (!node) throw new Error(`missing button ${text}; text=${root.textContent?.slice(0, 500) ?? ''}`)
  return node
}

function input(id: string): HTMLInputElement | HTMLTextAreaElement | HTMLSelectElement {
  const node = host?.querySelector<HTMLInputElement | HTMLTextAreaElement | HTMLSelectElement>(`#${id}`)
  if (!node) throw new Error(`missing input ${id}`)
  return node
}

async function fill(id: string, value: string): Promise<void> {
  const node = input(id)
  node.value = value
  node.dispatchEvent(new Event('input', { bubbles: true }))
  await nextTick()
}

async function chooseType(value: string): Promise<void> {
  const select = input('quiz-question-new-type') as HTMLSelectElement
  select.value = value
  select.dispatchEvent(new Event('change', { bubbles: true }))
  await nextTick()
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
  vi.restoreAllMocks()
  document.body.innerHTML = ''
})

describe('QuizSettingsTab', () => {
  it('hides the tab without canManageQuiz and makes no management request', () => {
    const root = mount({ ...COURSE, capabilities: { ...COURSE.capabilities, canManageQuiz: false } })
    expect(root.textContent).toBe('')
    expect(mock.history.get).toHaveLength(0)
  })

  it('loads independent quiz configuration for a published read-only course and renders plain text', async () => {
    mock.onGet(QUIZ_URL).reply(200, ok(QUIZ))
    const root = mount()
    await until(() => root.textContent?.includes('题目列表') === true, () => root.textContent ?? '')
    expect(root.textContent).toContain('测验配置独立于课程审核')
    expect(root.textContent).toContain(QUESTION.stem)
    expect(root.textContent).toContain('正确答案')
    expect(root.querySelector('.question-item img')).toBeNull()
    expect(root.innerHTML).toContain('&lt;img')
    expect(input('quiz-config-title').value).toBe('课程测验')
  })

  it('validates and saves configuration with its optimistic-lock version', async () => {
    mock.onGet(QUIZ_URL).reply(200, ok(QUIZ))
    mock.onPut(QUIZ_URL).reply(200, ok({ ...QUIZ, title: '更新测验', version: 3 }))
    const root = mount()
    await until(() => root.textContent?.includes('题目列表') === true, () => root.textContent ?? '')
    await fill('quiz-config-title', '')
    root.querySelector('.config-form')?.dispatchEvent(new Event('submit', { bubbles: true, cancelable: true }))
    await nextTick()
    expect(root.textContent).toContain('请填写测验名称')
    expect(mock.history.put).toHaveLength(0)

    await fill('quiz-config-title', '更新测验')
    await fill('quiz-config-description', '新说明')
    root.querySelector('.config-form')?.dispatchEvent(new Event('submit', { bubbles: true, cancelable: true }))
    await until(() => root.textContent?.includes('测验配置已保存') === true, () => root.textContent ?? '')
    expect(JSON.parse(String(mock.history.put[0]?.data))).toEqual({
      enabled: true, title: '更新测验', description: '新说明', version: 2,
    })
  })

  it('creates a missing configuration before allowing questions', async () => {
    mock.onGet(QUIZ_URL).reply(404, failure('NOT_FOUND'))
    mock.onPut(QUIZ_URL).reply(201, ok({ ...QUIZ, id: 'quiz-new', version: 0, questions: [], questionCount: 0, totalScore: 0 }))
    const root = mount()
    await until(() => root.textContent?.includes('尚未配置测验') === true, () => root.textContent ?? '')
    button('新增题目').click()
    await nextTick()
    expect(root.textContent).toContain('请先保存测验配置')
    expect(mock.history.post).toHaveLength(0)

    root.querySelector('.config-form')?.dispatchEvent(new Event('submit', { bubbles: true, cancelable: true }))
    await until(() => root.textContent?.includes('测验配置已保存') === true, () => root.textContent ?? '')
    expect(JSON.parse(String(mock.history.put[0]?.data))).toMatchObject({ enabled: false, version: 0 })
    expect(button('新增题目').disabled).toBe(false)
  })

  it('validates question type, score and correct answers before creating', async () => {
    mock.onGet(QUIZ_URL).replyOnce(200, ok(QUIZ)).onGet(QUIZ_URL).reply(200, ok({
      ...QUIZ, version: 3, questionCount: 2, totalScore: 20, questions: [QUESTION, { ...QUESTION, id: 'question-2', sortOrder: 2 }],
    }))
    mock.onPost(QUESTIONS_URL).reply(201, ok({ ...QUESTION, id: 'question-2', sortOrder: 2 }))
    const root = mount()
    await until(() => root.textContent?.includes('题目列表') === true, () => root.textContent ?? '')
    button('新增题目').click()
    await nextTick()
    const dialog = root.querySelector<HTMLElement>('[role="dialog"]')!
    button('新增题目', dialog).click()
    await nextTick()
    expect(dialog.textContent).toContain('请填写题干')
    expect(mock.history.post).toHaveLength(0)

    await fill('quiz-question-new-stem', '新题干')
    await fill('quiz-question-new-score', '0')
    button('新增题目', dialog).click()
    await nextTick()
    expect(dialog.textContent).toContain('题目分值必须为正整数')

    await fill('quiz-question-new-score', '5')
    await chooseType('MULTIPLE_CHOICE')
    const correct = dialog.querySelector<HTMLInputElement>('input[type="checkbox"]:checked')!
    correct.checked = false
    correct.dispatchEvent(new Event('change', { bubbles: true }))
    await nextTick()
    button('新增题目', dialog).click()
    await nextTick()
    expect(dialog.textContent).toContain('多选题至少需要设置一个正确答案')

    correct.checked = true
    correct.dispatchEvent(new Event('change', { bubbles: true }))
    await nextTick()
    button('新增题目', dialog).click()
    await until(() => root.textContent?.includes('题目已保存') === true, () => root.textContent ?? '')
    expect(JSON.parse(String(mock.history.post[0]?.data))).toMatchObject({
      type: 'MULTIPLE_CHOICE', stem: '新题干', score: 5, sortOrder: 2,
    })
  })

  it('keeps an edit draft on version conflict and permits same-count option edits', async () => {
    mock.onGet(QUIZ_URL)
      .replyOnce(200, ok(QUIZ))
      .onGet(QUIZ_URL)
      .replyOnce(200, ok({ ...QUIZ, version: 3, questions: [{ ...QUESTION, version: 5 }] }))
      .onGet(QUIZ_URL)
      .reply(200, ok({ ...QUIZ, version: 4, questions: [{ ...QUESTION, stem: '更新题干', version: 5 }] }))
    mock.onPatch(QUESTION_URL).replyOnce(409, failure('VERSION_CONFLICT'))
    mock.onPatch(QUESTION_URL).reply(200, ok({ ...QUESTION, stem: '更新题干', version: 5 }))
    const root = mount()
    await until(() => root.textContent?.includes('题目列表') === true, () => root.textContent ?? '')
    button('编辑').click()
    await nextTick()
    let dialog = root.querySelector<HTMLElement>('[role="dialog"]')!
    await fill('quiz-question-question-1-stem', '我的题干草稿')
    button('保存题目', dialog).click()
    await until(() => dialog.textContent?.includes('数据已被他人修改') === true, () => dialog.textContent ?? '')
    expect(input('quiz-question-question-1-stem').value).toBe('我的题干草稿')
    expect(mock.history.patch).toHaveLength(1)

    button('取消', dialog).click()
    await nextTick()
    button('重新加载').click()
    await until(() => mock.history.get.length === 2, () => 'missing reload')
    button('编辑').click()
    await nextTick()
    dialog = root.querySelector<HTMLElement>('[role="dialog"]')!
    await fill('quiz-question-question-1-stem', '更新题干')
    button('保存题目', dialog).click()
    await until(() => root.textContent?.includes('题目已保存') === true, () => root.textContent ?? '')
    const patches = mock.history.patch
    expect(JSON.parse(String(patches[1]?.data))).toMatchObject({ version: 5, stem: '更新题干' })
    expect(JSON.parse(String(patches[1]?.data)).options).toHaveLength(2)
  })

  it('requires delete confirmation and reloads after a successful delete', async () => {
    mock.onGet(QUIZ_URL).replyOnce(200, ok(QUIZ)).onGet(QUIZ_URL).reply(200, ok({
      ...QUIZ, questions: [], questionCount: 0, totalScore: 0, version: 3,
    }))
    mock.onDelete(QUESTION_URL).reply(204)
    const root = mount()
    await until(() => root.textContent?.includes('题目列表') === true, () => root.textContent ?? '')
    button('删除').click()
    await nextTick()
    expect(root.querySelector('[role="alertdialog"]')?.textContent).toContain('确认删除题目')
    expect(mock.history.delete).toHaveLength(0)
    button('取消').click()
    await nextTick()
    expect(mock.history.delete).toHaveLength(0)

    button('删除').click()
    await nextTick()
    button('确认删除').click()
    await until(() => root.textContent?.includes('题目已删除') === true, () => root.textContent ?? '')
    expect(mock.history.delete).toHaveLength(1)
    expect(root.textContent).toContain('尚未配置题目')
  })

  it('surfaces active-attempt protection for deletion and option-count changes', async () => {
    mock.onGet(QUIZ_URL).reply(200, ok(QUIZ))
    mock.onDelete(QUESTION_URL).reply(409, failure('QUIZ_HAS_ACTIVE_ATTEMPTS'))
    mock.onPatch(QUESTION_URL).reply(409, failure('QUIZ_HAS_ACTIVE_ATTEMPTS'))
    const root = mount()
    await until(() => root.textContent?.includes('题目列表') === true, () => root.textContent ?? '')
    button('删除').click()
    await nextTick()
    button('确认删除').click()
    await until(() => root.textContent?.includes('存在进行中作答') === true, () => root.textContent ?? '')
    expect(root.textContent).toContain('不能删除题目或增删选项数量')

    button('编辑').click()
    await nextTick()
    const dialog = root.querySelector<HTMLElement>('[role="dialog"]')!
    button('添加选项', dialog).click()
    await nextTick()
    button('保存题目', dialog).click()
    await until(() => dialog.textContent?.includes('已有进行中作答') === true, () => dialog.textContent ?? '')
    expect(JSON.parse(String(mock.history.patch[0]?.data)).options).toHaveLength(3)
  })
})
