import type { AxiosError } from 'axios'

import { ApiError, apiClient } from '@/api/client'
import type { ApiEnvelope } from '@/api/types'

export type QuizQuestionType = 'SINGLE_CHOICE' | 'MULTIPLE_CHOICE' | 'TRUE_FALSE'
export type QuizAttemptStatus = 'STARTED' | 'IN_PROGRESS' | 'SUBMITTED'
export type QuizAvailableAction = 'START' | 'VIEW_RESULT' | 'RETAKE'
export type QuizStatisticsSort = 'latestSubmittedAt' | 'attemptCount' | 'latestScore' | 'displayName'

export interface QuizSummary {
  title: string
  questionCount: number
  totalScore: number
}

export interface LearnerQuizSummary extends QuizSummary {
  description: string | null
}

export interface LearnerQuizOption {
  id: string
  text: string
}

export interface LearnerQuizQuestion {
  id: string
  type: QuizQuestionType
  stem: string
  score: number
  sortOrder: number
  options: LearnerQuizOption[]
}

export interface LearnerQuizAnswer {
  questionId: string
  optionIds: string[]
}

export interface QuizAttemptData {
  attemptId: string
  status: QuizAttemptStatus
  version: number
  startedAt: string
  quiz: LearnerQuizSummary
  questions: LearnerQuizQuestion[]
  answers: LearnerQuizAnswer[]
  answeredCount: number
}

export interface QuizLatestAttempt {
  id: string
  score: number
  totalScore: number
  submittedAt: string
}

export interface AvailableQuizItem {
  course: { id: string; title: string }
  quiz: QuizSummary
  answered: boolean
  latestAttempt: QuizLatestAttempt | null
  action: QuizAvailableAction
}

export interface AvailableQuizData {
  items: AvailableQuizItem[]
  total: number
  page: number
  pageSize: number
  totalPages: number
}

export interface QuizDescriptionData extends LearnerQuizSummary {
  optional: boolean
  allowRetake: boolean
  questionTypes: Array<{ type: QuizQuestionType; instruction: string }>
  latestAttempt: QuizLatestAttempt | null
}

export interface QuizSelectedOption {
  optionId: string
  text: string
}

export interface QuizQuestionResult {
  questionId: string
  type: QuizQuestionType
  stem: string
  score: number
  totalScore: number
  selectedOptions: QuizSelectedOption[]
}

export interface QuizResultData {
  attemptId: string
  status: 'SUBMITTED'
  score: number
  totalScore: number
  submittedAt: string
  questionResults: QuizQuestionResult[]
}

export interface ManagementQuizOption {
  id: string
  text: string
  correct: boolean
  sortOrder: number
}

export interface ManagementQuizQuestion {
  id: string
  type: QuizQuestionType
  stem: string
  score: number
  sortOrder: number
  version: number
  options: ManagementQuizOption[]
}

export interface ManagementQuizData {
  id: string
  courseId: string
  enabled: boolean
  title: string
  description: string | null
  version: number
  questionCount: number
  totalScore: number
  questions: ManagementQuizQuestion[]
}

export interface QuizOptionInput {
  text: string
  correct: boolean
}

export interface QuizQuestionInput {
  type: QuizQuestionType
  stem: string
  score: number
  sortOrder: number
  options: QuizOptionInput[]
}

export interface UpdateQuizQuestionInput {
  version: number
  type?: QuizQuestionType
  stem?: string
  score?: number
  sortOrder?: number
  options?: QuizOptionInput[]
}

export interface UpsertQuizInput {
  enabled: boolean
  title: string
  description: string | null
  version: number
}

export interface QuizLearnerStatisticsItem {
  learner: { id: string; displayName: string }
  attemptCount: number
  latestScore: number
  latestSubmittedAt: string
}

export interface QuizStatisticsData {
  participantCount: number
  attemptCount: number
  averageScore: number | null
  scoreDistribution: Array<{ range: string; count: number }>
  items: QuizLearnerStatisticsItem[]
  total: number
  page: number
  pageSize: number
  totalPages: number
}

export interface AvailableQuizQuery {
  keyword?: string
  courseId?: string
  answered?: boolean
  page?: number
  pageSize?: number
}

export interface QuizStatisticsQuery {
  courseId?: string
  quizId?: string
  userId?: string
  dateFrom?: string
  dateTo?: string
  sort?: QuizStatisticsSort
  page?: number
  pageSize?: number
}

type JsonRecord = Record<string, unknown>

const QUESTION_TYPES: readonly QuizQuestionType[] = ['SINGLE_CHOICE', 'MULTIPLE_CHOICE', 'TRUE_FALSE']
const ATTEMPT_STATUSES: readonly QuizAttemptStatus[] = ['STARTED', 'IN_PROGRESS', 'SUBMITTED']
const AVAILABLE_ACTIONS: readonly QuizAvailableAction[] = ['START', 'VIEW_RESULT', 'RETAKE']
const STATISTICS_SORTS: readonly QuizStatisticsSort[] = [
  'latestSubmittedAt', 'attemptCount', 'latestScore', 'displayName',
]
const FORBIDDEN_LEARNER_FIELDS = new Set([
  'correct', 'correctAnswer', 'correctOptionIds', 'isCorrect', 'answerExplanation', 'explanation',
])

function invalid(message = '测验接口响应格式不正确'): never {
  throw new ApiError(message, 'INVALID_RESPONSE')
}

function record(value: unknown, label: string): JsonRecord {
  if (typeof value !== 'object' || value === null || Array.isArray(value)) invalid(`${label}格式不正确`)
  return value as JsonRecord
}

function array(value: unknown, label: string): unknown[] {
  if (!Array.isArray(value)) invalid(`${label}格式不正确`)
  return value
}

function text(value: unknown, label: string): string {
  if (typeof value !== 'string' || value.length === 0) invalid(`${label}格式不正确`)
  return value
}

function nullableText(value: unknown, label: string): string | null {
  if (value === null) return null
  return text(value, label)
}

function boolean(value: unknown, label: string): boolean {
  if (typeof value !== 'boolean') invalid(`${label}格式不正确`)
  return value
}

function numberValue(value: unknown, label: string): number {
  if (typeof value !== 'number' || !Number.isFinite(value)) invalid(`${label}格式不正确`)
  return value
}

function integer(value: unknown, label: string, minimum = 0): number {
  const parsed = numberValue(value, label)
  if (!Number.isInteger(parsed) || parsed < minimum) invalid(`${label}格式不正确`)
  return parsed
}

function enumValue<T extends string>(value: unknown, values: readonly T[], label: string): T {
  if (typeof value !== 'string' || !values.includes(value as T)) invalid(`${label}格式不正确`)
  return value as T
}

function assertLearnerWhitelist(value: unknown): void {
  if (Array.isArray(value)) {
    value.forEach(assertLearnerWhitelist)
    return
  }
  if (typeof value !== 'object' || value === null) return
  for (const [key, child] of Object.entries(value)) {
    if (FORBIDDEN_LEARNER_FIELDS.has(key)) invalid('学员测验响应包含禁止的答案字段')
    assertLearnerWhitelist(child)
  }
}

function parseLatestAttempt(value: unknown): QuizLatestAttempt {
  const item = record(value, '最近作答')
  return {
    id: text(item.id, '作答 ID'),
    score: integer(item.score, '成绩'),
    totalScore: integer(item.totalScore, '成绩总分'),
    submittedAt: text(item.submittedAt, '交卷时间'),
  }
}

function parseNullableLatestAttempt(value: unknown): QuizLatestAttempt | null {
  return value === null ? null : parseLatestAttempt(value)
}

function parsePagination(value: JsonRecord) {
  return {
    total: integer(value.total, '总条数'),
    page: integer(value.page, '页码', 1),
    pageSize: integer(value.pageSize, '每页条数', 1),
    totalPages: integer(value.totalPages, '总页数'),
  }
}

function parseAvailableItem(value: unknown): AvailableQuizItem {
  assertLearnerWhitelist(value)
  const item = record(value, '可用测验')
  const course = record(item.course, '测验课程')
  const quiz = record(item.quiz, '测验摘要')
  const action = enumValue(item.action, AVAILABLE_ACTIONS, '测验操作')
  const latestAttempt = parseNullableLatestAttempt(item.latestAttempt)
  if (action !== 'START' && latestAttempt === null) invalid('测验操作缺少最近成绩')
  return {
    course: { id: text(course.id, '课程 ID'), title: text(course.title, '课程名称') },
    quiz: {
      title: text(quiz.title, '测验名称'),
      questionCount: integer(quiz.questionCount, '题目数量'),
      totalScore: integer(quiz.totalScore, '测验总分'),
    },
    answered: boolean(item.answered, '已作答状态'),
    latestAttempt,
    action,
  }
}

function parseAvailableData(value: unknown): AvailableQuizData {
  assertLearnerWhitelist(value)
  const data = record(value, '测验列表')
  return {
    items: array(data.items, '测验列表').map(parseAvailableItem),
    ...parsePagination(data),
  }
}

function parseDescription(value: unknown): QuizDescriptionData {
  assertLearnerWhitelist(value)
  const data = record(value, '测验说明')
  return {
    title: text(data.title, '测验名称'),
    description: nullableText(data.description, '测验说明'),
    questionCount: integer(data.questionCount, '题目数量'),
    totalScore: integer(data.totalScore, '测验总分'),
    optional: boolean(data.optional, '选做标记'),
    allowRetake: boolean(data.allowRetake, '重考标记'),
    questionTypes: array(data.questionTypes, '题型说明').map((entry) => {
      const guide = record(entry, '题型说明')
      return {
        type: enumValue(guide.type, QUESTION_TYPES, '题型'),
        instruction: text(guide.instruction, '题型指引'),
      }
    }),
    latestAttempt: parseNullableLatestAttempt(data.latestAttempt),
  }
}

function parseLearnerOption(value: unknown): LearnerQuizOption {
  const option = record(value, '题目选项')
  return { id: text(option.id, '选项 ID'), text: text(option.text, '选项文本') }
}

function parseLearnerQuestion(value: unknown): LearnerQuizQuestion {
  const question = record(value, '题目')
  const options = array(question.options, '题目选项')
  if (options.length < 2) invalid('题目选项数量不正确')
  return {
    id: text(question.id, '题目 ID'),
    type: enumValue(question.type, QUESTION_TYPES, '题目类型'),
    stem: text(question.stem, '题干'),
    score: integer(question.score, '题目分值', 1),
    sortOrder: integer(question.sortOrder, '题目排序'),
    options: options.map(parseLearnerOption),
  }
}

function parseAttempt(value: unknown): QuizAttemptData {
  assertLearnerWhitelist(value)
  const data = record(value, '作答记录')
  const quiz = record(data.quiz, '作答测验')
  return {
    attemptId: text(data.attemptId, '作答 ID'),
    status: enumValue(data.status, ATTEMPT_STATUSES, '作答状态'),
    version: integer(data.version, '作答版本'),
    startedAt: text(data.startedAt, '开始时间'),
    quiz: {
      title: text(quiz.title, '测验名称'),
      description: nullableText(quiz.description, '测验说明'),
      questionCount: integer(quiz.questionCount, '题目数量'),
      totalScore: integer(quiz.totalScore, '测验总分'),
    },
    questions: array(data.questions, '题目列表').map(parseLearnerQuestion),
    answers: array(data.answers, '答案列表').map((entry) => {
      const answer = record(entry, '答案')
      return {
        questionId: text(answer.questionId, '答案题目 ID'),
        optionIds: array(answer.optionIds, '答案选项').map((id) => text(id, '答案选项 ID')),
      }
    }),
    answeredCount: integer(data.answeredCount, '已答数量'),
  }
}

function parseSelectedOption(value: unknown): QuizSelectedOption {
  const option = record(value, '已选选项')
  return { optionId: text(option.optionId, '选项 ID'), text: text(option.text, '选项文本') }
}

function parseQuestionResult(value: unknown): QuizQuestionResult {
  const result = record(value, '题目结果')
  return {
    questionId: text(result.questionId, '题目 ID'),
    type: enumValue(result.type, QUESTION_TYPES, '题目类型'),
    stem: text(result.stem, '题干'),
    score: integer(result.score, '题目得分'),
    totalScore: integer(result.totalScore, '题目总分', 1),
    selectedOptions: array(result.selectedOptions, '已选选项').map(parseSelectedOption),
  }
}

function parseResult(value: unknown): QuizResultData {
  assertLearnerWhitelist(value)
  const data = record(value, '测验结果')
  if (data.status !== 'SUBMITTED') invalid('测验结果状态不正确')
  return {
    attemptId: text(data.attemptId, '作答 ID'),
    status: 'SUBMITTED',
    score: integer(data.score, '测验得分'),
    totalScore: integer(data.totalScore, '测验总分'),
    submittedAt: text(data.submittedAt, '交卷时间'),
    questionResults: array(data.questionResults, '题目结果').map(parseQuestionResult),
  }
}

function parseManagementOption(value: unknown): ManagementQuizOption {
  const option = record(value, '管理端选项')
  return {
    id: text(option.id, '选项 ID'),
    text: text(option.text, '选项文本'),
    correct: boolean(option.correct, '正确标记'),
    sortOrder: integer(option.sortOrder, '选项排序'),
  }
}

function parseManagementQuestion(value: unknown): ManagementQuizQuestion {
  const question = record(value, '管理端题目')
  const options = array(question.options, '管理端选项')
  if (options.length < 2) invalid('题目选项数量不正确')
  return {
    id: text(question.id, '题目 ID'),
    type: enumValue(question.type, QUESTION_TYPES, '题目类型'),
    stem: text(question.stem, '题干'),
    score: integer(question.score, '题目分值', 1),
    sortOrder: integer(question.sortOrder, '题目排序'),
    version: integer(question.version, '题目版本'),
    options: options.map(parseManagementOption),
  }
}

function parseManagementQuiz(value: unknown): ManagementQuizData {
  const data = record(value, '测验配置')
  return {
    id: text(data.id, '测验 ID'),
    courseId: text(data.courseId, '课程 ID'),
    enabled: boolean(data.enabled, '启用状态'),
    title: text(data.title, '测验名称'),
    description: nullableText(data.description, '测验说明'),
    version: integer(data.version, '测验版本'),
    questionCount: integer(data.questionCount, '题目数量'),
    totalScore: integer(data.totalScore, '测验总分'),
    questions: array(data.questions, '题目列表').map(parseManagementQuestion),
  }
}

function parseStatistics(value: unknown): QuizStatisticsData {
  const data = record(value, '测验统计')
  const average = data.averageScore === null ? null : numberValue(data.averageScore, '平均分')
  return {
    participantCount: integer(data.participantCount, '参与人数'),
    attemptCount: integer(data.attemptCount, '作答次数'),
    averageScore: average,
    scoreDistribution: array(data.scoreDistribution, '分数分布').map((entry) => {
      const item = record(entry, '分数分布')
      return { range: text(item.range, '分数区间'), count: integer(item.count, '区间人数') }
    }),
    items: array(data.items, '学员明细').map((entry) => {
      const item = record(entry, '学员明细')
      const learner = record(item.learner, '学员')
      return {
        learner: { id: text(learner.id, '学员 ID'), displayName: text(learner.displayName, '学员名称') },
        attemptCount: integer(item.attemptCount, '作答次数'),
        latestScore: integer(item.latestScore, '最近成绩'),
        latestSubmittedAt: text(item.latestSubmittedAt, '最近交卷时间'),
      }
    }),
    ...parsePagination(data),
  }
}

function unwrapData<T>(envelope: ApiEnvelope<unknown> | undefined): unknown {
  const data = envelope?.data
  if (data === undefined || data === null) invalid('服务端响应缺少数据字段')
  return data
}

function requireIdempotencyKey(key: string): string {
  if (typeof key !== 'string' || !key.trim()) throw new ApiError('缺少幂等键', 'INVALID_REQUEST')
  return key
}

function queryString(query: Record<string, string | number | boolean | undefined>): URLSearchParams {
  const params = new URLSearchParams()
  for (const [key, value] of Object.entries(query)) {
    if (value !== undefined && value !== '') params.set(key, String(value))
  }
  return params
}

function validatePagination(page: number | undefined, pageSize: number | undefined): void {
  if (page !== undefined && (!Number.isInteger(page) || page < 1)) {
    throw new ApiError('页码必须为正整数', 'INVALID_REQUEST')
  }
  if (pageSize !== undefined && (!Number.isInteger(pageSize) || pageSize < 1 || pageSize > 100)) {
    throw new ApiError('每页条数必须为 1～100', 'INVALID_REQUEST')
  }
}

function encodeId(id: string): string {
  return encodeURIComponent(id)
}

export async function getAvailableQuizzes(query: AvailableQuizQuery = {}): Promise<AvailableQuizData> {
  validatePagination(query.page, query.pageSize)
  const params = queryString({
    keyword: query.keyword?.trim(),
    courseId: query.courseId?.trim(),
    answered: query.answered,
    page: query.page,
    pageSize: query.pageSize,
  })
  const response = await apiClient.get<ApiEnvelope<unknown>>('/quizzes/available', { params })
  return parseAvailableData(unwrapData(response.data))
}

export async function getQuizDescription(courseId: string): Promise<QuizDescriptionData> {
  const response = await apiClient.get<ApiEnvelope<unknown>>(`/courses/${encodeId(courseId)}/quiz`)
  return parseDescription(unwrapData(response.data))
}

export async function startOrResumeQuizAttempt(courseId: string, idempotencyKey: string): Promise<QuizAttemptData> {
  const response = await apiClient.post<ApiEnvelope<unknown>>(
    `/courses/${encodeId(courseId)}/quiz/attempts`,
    undefined,
    { headers: { 'Idempotency-Key': requireIdempotencyKey(idempotencyKey) } },
  )
  return parseAttempt(unwrapData(response.data))
}

export async function saveQuizAnswers(
  attemptId: string,
  payload: { version: number; answers: LearnerQuizAnswer[] },
): Promise<QuizAttemptData> {
  const response = await apiClient.put<ApiEnvelope<unknown>>(
    `/quiz-attempts/${encodeId(attemptId)}/answers`,
    { version: payload.version, answers: payload.answers.map((answer) => ({
      questionId: answer.questionId,
      optionIds: [...answer.optionIds],
    })) },
  )
  return parseAttempt(unwrapData(response.data))
}

export async function submitQuizAttempt(
  attemptId: string,
  payload: { version: number },
  idempotencyKey: string,
): Promise<QuizResultData> {
  const response = await apiClient.post<ApiEnvelope<unknown>>(
    `/quiz-attempts/${encodeId(attemptId)}/submit`,
    { version: payload.version },
    { headers: { 'Idempotency-Key': requireIdempotencyKey(idempotencyKey) } },
  )
  return parseResult(unwrapData(response.data))
}

export async function getQuizAttemptResult(attemptId: string): Promise<QuizResultData> {
  const response = await apiClient.get<ApiEnvelope<unknown>>(`/quiz-attempts/${encodeId(attemptId)}`)
  return parseResult(unwrapData(response.data))
}

export async function getManagementQuiz(courseId: string): Promise<ManagementQuizData> {
  const response = await apiClient.get<ApiEnvelope<unknown>>(`/management/courses/${encodeId(courseId)}/quiz`)
  return parseManagementQuiz(unwrapData(response.data))
}

export async function upsertManagementQuiz(courseId: string, payload: UpsertQuizInput): Promise<ManagementQuizData> {
  const response = await apiClient.put<ApiEnvelope<unknown>>(
    `/management/courses/${encodeId(courseId)}/quiz`,
    {
      enabled: payload.enabled,
      title: payload.title,
      description: payload.description,
      version: payload.version,
    },
  )
  return parseManagementQuiz(unwrapData(response.data))
}

export async function createManagementQuizQuestion(
  courseId: string,
  payload: QuizQuestionInput,
): Promise<ManagementQuizQuestion> {
  const response = await apiClient.post<ApiEnvelope<unknown>>(
    `/management/courses/${encodeId(courseId)}/quiz/questions`,
    payload,
  )
  return parseManagementQuestion(unwrapData(response.data))
}

export async function updateManagementQuizQuestion(
  courseId: string,
  questionId: string,
  payload: UpdateQuizQuestionInput,
): Promise<ManagementQuizQuestion> {
  const response = await apiClient.patch<ApiEnvelope<unknown>>(
    `/management/courses/${encodeId(courseId)}/quiz/questions/${encodeId(questionId)}`,
    payload,
  )
  return parseManagementQuestion(unwrapData(response.data))
}

export async function deleteManagementQuizQuestion(courseId: string, questionId: string): Promise<void> {
  await apiClient.delete(`/management/courses/${encodeId(courseId)}/quiz/questions/${encodeId(questionId)}`)
}

export async function getQuizStatistics(query: QuizStatisticsQuery = {}): Promise<QuizStatisticsData> {
  validatePagination(query.page, query.pageSize)
  if (query.dateFrom && query.dateTo && query.dateFrom > query.dateTo) {
    throw new ApiError('开始日期不得晚于结束日期', 'INVALID_REQUEST')
  }
  if (query.sort && !STATISTICS_SORTS.includes(query.sort)) {
    throw new ApiError('排序字段不正确', 'INVALID_REQUEST')
  }
  const params = queryString({
    courseId: query.courseId?.trim(),
    quizId: query.quizId?.trim(),
    userId: query.userId?.trim(),
    dateFrom: query.dateFrom,
    dateTo: query.dateTo,
    sort: query.sort,
    page: query.page,
    pageSize: query.pageSize,
  })
  const response = await apiClient.get<ApiEnvelope<unknown>>('/management/quiz-statistics', { params })
  return parseStatistics(unwrapData(response.data))
}

export function newQuizIdempotencyKey(): string {
  if (typeof globalThis.crypto?.randomUUID === 'function') return globalThis.crypto.randomUUID()
  return `quiz-${Date.now()}-${Math.random().toString(16).slice(2)}`
}

export interface QuizErrorDisplay {
  code: string
  message: string
  field?: string
}

export function describeQuizError(error: unknown): QuizErrorDisplay {
  if (error instanceof ApiError) {
    const field = error.errors?.[0]?.field
    if (error.code === 'VERSION_CONFLICT') {
      return { code: error.code, field, message: '数据已被他人修改。草稿已保留，请重新加载最新版本后再提交。' }
    }
    if (error.code === 'VALIDATION_ERROR' || error.code === 'INVALID_REQUEST') {
      const messages: Record<string, string> = {
        title: '测验名称不能为空，且不能超过 200 个字符。',
        description: '测验说明不能超过 5000 个字符。',
        stem: '题干不能为空，且不能超过 5000 个字符。',
        score: '题目分值必须为正整数。',
        sortOrder: '排序必须为整数，且不能与现有题目重复。',
        options: '请检查选项数量、文本和正确答案数量。',
        type: '请选择有效的题目类型。',
      }
      return { code: error.code, field, message: messages[field ?? ''] ?? '请求参数不正确，请检查后重试。' }
    }
    const messages: Record<string, string> = {
      FORBIDDEN: '当前账号没有执行该操作的权限。',
      COURSE_NOT_FOUND: '课程不存在或不可见。',
      QUIZ_NOT_ENABLED: '本课程尚未开启选做测验。',
      ATTEMPT_NOT_FOUND: '作答记录不存在或不属于当前账号。',
      ATTEMPT_NOT_SUBMITTED: '该作答尚未交卷，请从测验中心恢复作答。',
      ATTEMPT_ALREADY_SUBMITTED: '该作答已经交卷，请查看结果。',
      QUIZ_HAS_NO_QUESTIONS: '测验尚未配置题目，暂时无法作答。',
      QUIZ_HAS_ACTIVE_ATTEMPTS: '已有进行中作答：不能删除题目或改变选项数量；同数量选项、题干、分值和排序仍可编辑。',
      COURSE_NOT_PUBLISHED: '课程未发布，暂时不能参加测验。',
      IDEMPOTENCY_CONFLICT: '幂等键对应的请求内容不一致，请重新发起操作。',
      NETWORK_ERROR: '网络连接异常，请检查网络后重试。',
    }
    return { code: error.code, field, message: messages[error.code] ?? '操作未能完成，请稍后重试。' }
  }
  const axiosError = error as AxiosError
  if (axiosError?.isAxiosError && !axiosError.response) {
    return { code: 'NETWORK_ERROR', message: '网络连接异常，请检查网络后重试。' }
  }
  return { code: 'UNKNOWN', message: '操作未能完成，请稍后重试。' }
}
