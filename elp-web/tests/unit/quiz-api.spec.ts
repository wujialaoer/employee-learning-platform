import type { AxiosRequestConfig } from 'axios'
import MockAdapter from 'axios-mock-adapter'
import { afterEach, beforeEach, describe, expect, it } from 'vitest'

import { apiClient } from '@/api/client'
import {
  createManagementQuizQuestion,
  deleteManagementQuizQuestion,
  getAvailableQuizzes,
  getManagementQuiz,
  getQuizAttemptResult,
  getQuizDescription,
  getQuizStatistics,
  saveQuizAnswers,
  startOrResumeQuizAttempt,
  submitQuizAttempt,
  updateManagementQuizQuestion,
  upsertManagementQuiz,
} from '@/api/quizzes'

const mock = new MockAdapter(apiClient)
const COURSE_ID = 'course-1'
const ATTEMPT_ID = 'attempt-1'
const QUESTION_ID = 'question-1'
const OPTION_A = 'option-a'
const OPTION_B = 'option-b'

const ATTEMPT = {
  attemptId: ATTEMPT_ID,
  status: 'IN_PROGRESS',
  version: 3,
  startedAt: '2026-11-28T00:00:00Z',
  quiz: { title: '课程测验', description: '检验学习成果', questionCount: 1, totalScore: 10 },
  questions: [{
    id: QUESTION_ID,
    type: 'SINGLE_CHOICE',
    stem: '<img src=x onerror="window.attacked=1">',
    score: 10,
    sortOrder: 1,
    options: [{ id: OPTION_A, text: '选项 A' }, { id: OPTION_B, text: '选项 B' }],
  }],
  answers: [{ questionId: QUESTION_ID, optionIds: [OPTION_B] }],
  answeredCount: 1,
}

const RESULT = {
  attemptId: ATTEMPT_ID,
  status: 'SUBMITTED',
  score: 10,
  totalScore: 10,
  submittedAt: '2026-11-28T00:10:00Z',
  questionResults: [{
    questionId: QUESTION_ID,
    type: 'SINGLE_CHOICE',
    stem: ATTEMPT.questions[0].stem,
    score: 10,
    totalScore: 10,
    selectedOptions: [{ optionId: OPTION_B, text: '选项 B' }],
  }],
}

const DESCRIPTION = {
  title: '课程测验',
  description: '选做说明',
  questionCount: 1,
  totalScore: 10,
  optional: true,
  allowRetake: true,
  questionTypes: [{ type: 'SINGLE_CHOICE', instruction: '选择一个选项' }],
  latestAttempt: null,
}

const MANAGEMENT_QUIZ = {
  id: 'quiz-1',
  courseId: COURSE_ID,
  enabled: true,
  title: '课程测验',
  description: '选做说明',
  version: 2,
  questionCount: 1,
  totalScore: 10,
  questions: [{
    id: QUESTION_ID,
    type: 'SINGLE_CHOICE',
    stem: '题干',
    score: 10,
    sortOrder: 1,
    version: 4,
    options: [
      { id: OPTION_A, text: '选项 A', correct: false, sortOrder: 1 },
      { id: OPTION_B, text: '选项 B', correct: true, sortOrder: 2 },
    ],
  }],
}

const STATISTICS = {
  participantCount: 25,
  attemptCount: 40,
  averageScore: 78.5,
  scoreDistribution: [{ range: '0-59', count: 3 }, { range: '60-79', count: 12 }, { range: '80-100', count: 10 }],
  items: [{
    learner: { id: 'learner-1', displayName: '学员一' },
    attemptCount: 2,
    latestScore: 90,
    latestSubmittedAt: '2026-11-28T00:10:00Z',
  }],
  total: 25,
  page: 2,
  pageSize: 20,
  totalPages: 2,
}

function ok(data: unknown) {
  return { code: 'OK', message: 'success', data, requestId: 'req_quiz' }
}

function failure(code: string, message = '请求失败') {
  return { code, message, data: null, requestId: 'req_quiz_error' }
}

function headerOf(config: AxiosRequestConfig | undefined, name: string): string | undefined {
  const headers = config?.headers as Record<string, unknown> | undefined
  const value = headers?.[name] ?? headers?.[name.toLowerCase()]
  return typeof value === 'string' ? value : undefined
}

beforeEach(() => {
  mock.reset()
  mock.resetHistory()
})

afterEach(() => {
  mock.reset()
  mock.resetHistory()
})

describe('quiz learner API', () => {
  it('serializes whitelisted center filters, false values and pagination', async () => {
    mock.onGet('/quizzes/available').reply(200, ok({
      items: [{
        course: { id: COURSE_ID, title: '课程' },
        quiz: { title: '课程测验', questionCount: 1, totalScore: 10 },
        answered: false,
        latestAttempt: null,
        action: 'START',
      }],
      total: 1, page: 2, pageSize: 20, totalPages: 1,
    }))

    const data = await getAvailableQuizzes({ keyword: ' 课程 ', courseId: COURSE_ID, answered: false, page: 2, pageSize: 20 })
    expect(Object.fromEntries(mock.history.get[0]?.params ?? [])).toEqual({
      keyword: '课程', courseId: COURSE_ID, answered: 'false', page: '2', pageSize: '20',
    })
    expect(data.items[0].quiz).toEqual({ title: '课程测验', questionCount: 1, totalScore: 10 })
  })

  it('starts or resumes with an idempotency header and strips unknown learner fields', async () => {
    mock.onPost(`/courses/${COURSE_ID}/quiz/attempts`).reply(200, ok({
      ...ATTEMPT,
      questions: [{ ...ATTEMPT.questions[0], internalNote: 'not exposed' }],
    }))
    const data = await startOrResumeQuizAttempt(COURSE_ID, 'attempt-key')
    const request = mock.history.post[0]
    expect(headerOf(request, 'Idempotency-Key')).toBe('attempt-key')
    expect(data.questions[0]).toEqual(ATTEMPT.questions[0])
    expect(data.questions[0]).not.toHaveProperty('internalNote')
  })

  it('saves a complete answer snapshot with the attempt version', async () => {
    mock.onPut(`/quiz-attempts/${ATTEMPT_ID}/answers`).reply(200, ok({ ...ATTEMPT, version: 4 }))
    const data = await saveQuizAnswers(ATTEMPT_ID, {
      version: 3,
      answers: [{ questionId: QUESTION_ID, optionIds: [OPTION_B] }],
    })
    expect(JSON.parse(String(mock.history.put[0]?.data))).toEqual({
      version: 3,
      answers: [{ questionId: QUESTION_ID, optionIds: [OPTION_B] }],
    })
    expect(data.version).toBe(4)
  })

  it('submits with an idempotency header and returns only result whitelist fields', async () => {
    mock.onPost(`/quiz-attempts/${ATTEMPT_ID}/submit`).reply(200, ok({ ...RESULT, internalScore: 999 }))
    const data = await submitQuizAttempt(ATTEMPT_ID, { version: 4 }, 'submit-key')
    expect(headerOf(mock.history.post[0], 'Idempotency-Key')).toBe('submit-key')
    expect(JSON.parse(String(mock.history.post[0]?.data))).toEqual({ version: 4 })
    expect(data).toEqual(RESULT)
    expect(data).not.toHaveProperty('internalScore')
  })

  it('reads the description and a submitted result through course/attempt scoped paths', async () => {
    mock.onGet(`/courses/${COURSE_ID}/quiz`).reply(200, ok(DESCRIPTION))
    mock.onGet(`/quiz-attempts/${ATTEMPT_ID}`).reply(200, ok(RESULT))
    await expect(getQuizDescription(COURSE_ID)).resolves.toEqual(DESCRIPTION)
    await expect(getQuizAttemptResult(ATTEMPT_ID)).resolves.toEqual(RESULT)
  })

  it.each([
    ['description', () => getQuizDescription(COURSE_ID), `/courses/${COURSE_ID}/quiz`, { ...DESCRIPTION, correct: true }],
    ['attempt', () => startOrResumeQuizAttempt(COURSE_ID, 'key'), `/courses/${COURSE_ID}/quiz/attempts`, {
      ...ATTEMPT,
      questions: [{ ...ATTEMPT.questions[0], options: [{ ...ATTEMPT.questions[0].options[0], correct: false }] }],
    }],
    ['result', () => getQuizAttemptResult(ATTEMPT_ID), `/quiz-attempts/${ATTEMPT_ID}`, {
      ...RESULT,
      questionResults: [{ ...RESULT.questionResults[0], correctOptionIds: [OPTION_B], answerExplanation: '解析' }],
    }],
  ])('rejects forbidden answer fields in learner %s responses', async (_name, request, url, payload) => {
    mock.onGet(url).reply(200, ok(payload))
    mock.onPost(url).reply(200, ok(payload))
    await expect(request()).rejects.toMatchObject({ code: 'INVALID_RESPONSE' })
  })

  it('propagates not-submitted, hidden-attempt and version-conflict errors', async () => {
    mock.onGet(`/quiz-attempts/${ATTEMPT_ID}`).reply(409, failure('ATTEMPT_NOT_SUBMITTED'))
    await expect(getQuizAttemptResult(ATTEMPT_ID)).rejects.toMatchObject({ code: 'ATTEMPT_NOT_SUBMITTED' })

    mock.resetHandlers()
    mock.onGet('/quiz-attempts/other').reply(404, failure('ATTEMPT_NOT_FOUND'))
    await expect(getQuizAttemptResult('other')).rejects.toMatchObject({ code: 'ATTEMPT_NOT_FOUND' })

    mock.resetHandlers()
    mock.onPut(`/quiz-attempts/${ATTEMPT_ID}/answers`).reply(409, failure('VERSION_CONFLICT'))
    await expect(saveQuizAnswers(ATTEMPT_ID, { version: 0, answers: [] })).rejects.toMatchObject({ code: 'VERSION_CONFLICT' })
  })

  it('requires non-empty idempotency keys before sending a request', async () => {
    await expect(startOrResumeQuizAttempt(COURSE_ID, '')).rejects.toMatchObject({ code: 'INVALID_REQUEST' })
    await expect(submitQuizAttempt(ATTEMPT_ID, { version: 1 }, '')).rejects.toMatchObject({ code: 'INVALID_REQUEST' })
    expect(mock.history.post).toHaveLength(0)
  })

  it('rejects malformed learner payloads instead of exposing partial data', async () => {
    mock.onGet('/quizzes/available').reply(200, ok({ items: 'invalid' }))
    await expect(getAvailableQuizzes()).rejects.toMatchObject({ code: 'INVALID_RESPONSE' })
  })
})

describe('quiz management API', () => {
  it('reads and upserts configuration with version and nullable description', async () => {
    mock.onGet(`/management/courses/${COURSE_ID}/quiz`).reply(200, ok(MANAGEMENT_QUIZ))
    mock.onPut(`/management/courses/${COURSE_ID}/quiz`).reply(200, ok({ ...MANAGEMENT_QUIZ, version: 3 }))
    await expect(getManagementQuiz(COURSE_ID)).resolves.toEqual(MANAGEMENT_QUIZ)
    const data = await upsertManagementQuiz(COURSE_ID, {
      enabled: true, title: '课程测验', description: null, version: 2,
    })
    expect(JSON.parse(String(mock.history.put[0]?.data))).toEqual({
      enabled: true, title: '课程测验', description: null, version: 2,
    })
    expect(data.version).toBe(3)
  })

  it('creates, updates and deletes questions through the management endpoints', async () => {
    const questionInput = {
      type: 'MULTIPLE_CHOICE' as const,
      stem: '多选',
      score: 5,
      sortOrder: 2,
      options: [{ text: 'A', correct: true }, { text: 'B', correct: false }],
    }
    mock.onPost(`/management/courses/${COURSE_ID}/quiz/questions`).reply(201, ok(MANAGEMENT_QUIZ.questions[0]))
    mock.onPatch(`/management/courses/${COURSE_ID}/quiz/questions/${QUESTION_ID}`).reply(200, ok({
      ...MANAGEMENT_QUIZ.questions[0], version: 5,
    }))
    mock.onDelete(`/management/courses/${COURSE_ID}/quiz/questions/${QUESTION_ID}`).reply(204)

    await expect(createManagementQuizQuestion(COURSE_ID, questionInput)).resolves.toEqual(MANAGEMENT_QUIZ.questions[0])
    await expect(updateManagementQuizQuestion(COURSE_ID, QUESTION_ID, {
      version: 4, stem: '更新题干', options: questionInput.options,
    })).resolves.toMatchObject({ version: 5 })
    await expect(deleteManagementQuizQuestion(COURSE_ID, QUESTION_ID)).resolves.toBeUndefined()
    expect(mock.history.delete[0]?.url).toContain(QUESTION_ID)
  })

  it('keeps management correct answers while stripping unknown fields', async () => {
    mock.onGet(`/management/courses/${COURSE_ID}/quiz`).reply(200, ok({
      ...MANAGEMENT_QUIZ,
      questions: [{ ...MANAGEMENT_QUIZ.questions[0], internalNote: 'hidden' }],
    }))
    const data = await getManagementQuiz(COURSE_ID)
    expect(data.questions[0].options[1].correct).toBe(true)
    expect(data.questions[0]).not.toHaveProperty('internalNote')
  })

  it('surfaces active-attempt protection for destructive question changes', async () => {
    mock.onDelete(`/management/courses/${COURSE_ID}/quiz/questions/${QUESTION_ID}`).reply(409, failure('QUIZ_HAS_ACTIVE_ATTEMPTS'))
    await expect(deleteManagementQuizQuestion(COURSE_ID, QUESTION_ID)).rejects.toMatchObject({ code: 'QUIZ_HAS_ACTIVE_ATTEMPTS' })
  })
})

describe('quiz statistics API', () => {
  it('serializes every supported filter, sort and learner pagination', async () => {
    mock.onGet('/management/quiz-statistics').reply(200, ok(STATISTICS))
    const data = await getQuizStatistics({
      courseId: COURSE_ID,
      quizId: 'quiz-1',
      userId: 'learner-1',
      dateFrom: '2026-11-01',
      dateTo: '2026-11-28',
      sort: 'latestScore',
      page: 2,
      pageSize: 20,
    })
    expect(Object.fromEntries(mock.history.get[0]?.params ?? [])).toEqual({
      courseId: COURSE_ID,
      quizId: 'quiz-1',
      userId: 'learner-1',
      dateFrom: '2026-11-01',
      dateTo: '2026-11-28',
      sort: 'latestScore',
      page: '2',
      pageSize: '20',
    })
    expect(data.participantCount).toBe(25)
    expect(data.items).toHaveLength(1)
  })

  it('accepts a null average score for an empty result', async () => {
    mock.onGet('/management/quiz-statistics').reply(200, ok({
      participantCount: 0, attemptCount: 0, averageScore: null, scoreDistribution: [], items: [],
      total: 0, page: 1, pageSize: 20, totalPages: 0,
    }))
    await expect(getQuizStatistics()).resolves.toMatchObject({ averageScore: null, items: [] })
  })

  it('rejects invalid date ranges and page sizes before sending', async () => {
    await expect(getQuizStatistics({ dateFrom: '2026-11-28', dateTo: '2026-11-01' })).rejects.toMatchObject({ code: 'INVALID_REQUEST' })
    await expect(getQuizStatistics({ pageSize: 101 })).rejects.toMatchObject({ code: 'INVALID_REQUEST' })
    expect(mock.history.get).toHaveLength(0)
  })
})
