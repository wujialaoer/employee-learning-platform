<script setup lang="ts">
import { onMounted, reactive, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'

import { loginLocation } from '@/api/auth/redirect'
import { isSessionLost } from '@/api/auth/auth'
import {
  describeQuizError,
  getAvailableQuizzes,
  type AvailableQuizData,
  type QuizAvailableAction,
} from '@/api/quizzes'
import { useUserStore } from '@/stores/user'

const route = useRoute()
const router = useRouter()
const userStore = useUserStore()
const data = ref<AvailableQuizData | null>(null)
const loading = ref(false)
const errorMessage = ref('')
const statusText = ref('正在加载测验中心……')
const page = ref(1)
const pageSize = ref(20)
const filters = reactive({
  keyword: '',
  courseId: '',
  answered: '' as '' | 'true' | 'false',
})

const actionLabels: Record<QuizAvailableAction, string> = {
  START: '开始测验',
  VIEW_RESULT: '查看结果',
  RETAKE: '重新作答',
}

function formatDateTime(value: string | null): string {
  if (!value) return '—'
  const date = new Date(value)
  if (Number.isNaN(date.getTime())) return value
  return new Intl.DateTimeFormat('zh-CN', {
    timeZone: 'Asia/Shanghai',
    year: 'numeric', month: '2-digit', day: '2-digit', hour: '2-digit', minute: '2-digit', hour12: false,
  }).format(date)
}

async function loadQuizzes(): Promise<void> {
  if (loading.value) return
  loading.value = true
  errorMessage.value = ''
  statusText.value = '正在加载测验中心……'
  try {
    data.value = await getAvailableQuizzes({
      keyword: filters.keyword || undefined,
      courseId: filters.courseId || undefined,
      answered: filters.answered === '' ? undefined : filters.answered === 'true',
      page: page.value,
      pageSize: pageSize.value,
    })
    statusText.value = `共 ${data.value.total} 门课程开启选做测验。`
  } catch (error) {
    if (isSessionLost(error)) {
      userStore.clearSession()
      await router.replace(loginLocation('/quizzes'))
      return
    }
    errorMessage.value = describeQuizError(error).message
    statusText.value = '测验中心加载失败，请重试。'
  } finally {
    loading.value = false
  }
}

function applyFilters(): void {
  page.value = 1
  void loadQuizzes()
}

function resetFilters(): void {
  filters.keyword = ''
  filters.courseId = ''
  filters.answered = ''
  page.value = 1
  void loadQuizzes()
}

function changePage(value: number): void {
  page.value = value
  void loadQuizzes()
}

function changePageSize(): void {
  page.value = 1
  void loadQuizzes()
}

function openAttempt(item: AvailableQuizData['items'][number]): void {
  const query = { courseId: item.course.id }
  if (item.action === 'VIEW_RESULT' && item.latestAttempt) {
    void router.push({ path: `/quizzes/attempts/${encodeURIComponent(item.latestAttempt.id)}`, query })
    return
  }
  void router.push({ path: '/quizzes/attempts/new', query })
}

watch(
  () => route.query.courseId,
  (value) => {
    const next = typeof value === 'string' ? value : ''
    if (next === filters.courseId) return
    filters.courseId = next
    page.value = 1
    if (!loading.value) void loadQuizzes()
  },
)

onMounted(() => {
  filters.courseId = typeof route.query.courseId === 'string' ? route.query.courseId : ''
  void loadQuizzes()
})
</script>

<template>
  <main class="page-stack quiz-center">
    <header class="page-heading">
      <div class="page-heading-copy">
        <h1>测验中心</h1>
        <p class="muted">选做测验用于检验学习成果，不设必过分数，不影响课程学习状态。</p>
      </div>
      <div class="page-actions">
        <el-button :loading="loading" @click="loadQuizzes">刷新</el-button>
      </div>
    </header>

    <section class="filter-panel surface-panel" aria-labelledby="quiz-filter-title">
      <h2 id="quiz-filter-title" class="sr-only">筛选测验</h2>
      <el-form class="ui-fbar quiz-filter" label-position="left" @submit.prevent="applyFilters">
        <el-form-item class="ui-fi" label="关键词">
          <el-input v-model="filters.keyword" name="keyword" clearable placeholder="课程或测验关键词" />
        </el-form-item>
        <el-form-item class="ui-fi" label="课程 ID">
          <el-input v-model="filters.courseId" name="courseId" clearable placeholder="可选" />
        </el-form-item>
        <el-form-item class="ui-fi" label="作答状态">
          <el-select v-model="filters.answered" name="answered">
            <el-option label="全部状态" value="" />
            <el-option label="未作答" value="false" />
            <el-option label="已作答" value="true" />
          </el-select>
        </el-form-item>
        <span class="ui-sp"></span>
        <el-button :disabled="loading" @click="resetFilters">重置</el-button>
        <el-button type="primary" native-type="submit" :loading="loading">筛选</el-button>
      </el-form>
    </section>

    <p class="page-status status" role="status" aria-live="polite">{{ statusText }}</p>
    <el-alert
      v-if="errorMessage"
      type="error"
      :closable="false"
      show-icon
      title="测验中心加载失败"
      :description="errorMessage"
    >
      <el-button type="primary" plain :loading="loading" @click="loadQuizzes">重新加载</el-button>
    </el-alert>

    <div v-if="loading && !data" class="quiz-grid" aria-hidden="true">
      <div v-for="placeholder in 6" :key="placeholder" class="ui-card quiz-card skeleton-card">
        <span class="skeleton-line short"></span>
        <span class="skeleton-line title"></span>
        <span class="skeleton-line medium"></span>
        <span class="skeleton-stats"></span>
      </div>
    </div>

    <div v-else-if="data && data.items.length === 0" class="ui-card page-empty quiz-empty">
      <strong>暂无符合条件的选做测验</strong>
      <p>可以调整关键词、课程 ID 或作答状态后重新筛选。</p>
      <el-button type="primary" plain :disabled="loading" @click="resetFilters">重置筛选</el-button>
    </div>

    <section v-else-if="data" class="quiz-grid" :aria-busy="loading" aria-label="可用测验列表">
      <article
        v-for="item in data.items"
        :key="item.course.id"
        class="ui-card quiz-card"
        :class="{ 'is-loading': loading }"
      >
        <div class="qz-top">
          <el-button
            class="course-link"
            link
            type="primary"
            :disabled="loading"
            @click="router.push(`/courses/${encodeURIComponent(item.course.id)}`)"
          >
            {{ item.course.title }}
          </el-button>
          <span class="ui-badge" :class="item.answered ? 'new' : ''">
            {{ item.answered ? '已作答' : '未作答' }}
          </span>
        </div>

        <div class="qz-title">
          <span class="qz-ic" aria-hidden="true">
            <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round">
              <path d="M9 4h6M8 6H6.5A1.5 1.5 0 0 0 5 7.5v12A1.5 1.5 0 0 0 6.5 21h11a1.5 1.5 0 0 0 1.5-1.5v-12A1.5 1.5 0 0 0 17.5 6H16M9 3h6v4H9V3Z" />
              <path d="m8.5 13 2 2 4.5-4.5" />
            </svg>
          </span>
          <div>
            <span class="qz-kicker">课程选做测验</span>
            <h2>{{ item.quiz.title }}</h2>
          </div>
        </div>

        <dl class="qz-stats">
          <div>
            <dt>题目数量</dt>
            <dd>{{ item.quiz.questionCount }}<small>题</small></dd>
          </div>
          <div>
            <dt>总分</dt>
            <dd>{{ item.quiz.totalScore }}<small>分</small></dd>
          </div>
          <div>
            <dt>最近成绩</dt>
            <dd :class="{ none: !item.latestAttempt }">
              {{ item.latestAttempt ? `${item.latestAttempt.score} / ${item.latestAttempt.totalScore}` : '暂无' }}
              <small v-if="item.latestAttempt">分</small>
            </dd>
          </div>
        </dl>

        <p class="qz-latest">
          <span v-if="item.latestAttempt">最近交卷：{{ formatDateTime(item.latestAttempt.submittedAt) }}</span>
          <span v-else>完成作答后可查看成绩与所选答案。</span>
        </p>

        <div class="qz-ft">
          <span class="ui-hint">选做 · 不影响学习状态</span>
          <el-button type="primary" size="small" :disabled="loading" @click="openAttempt(item)">
            {{ actionLabels[item.action] }}
          </el-button>
        </div>
      </article>
    </section>

    <div v-if="data && data.total > 0" class="table-pagination quiz-pagination">
      <span class="ui-total">共 {{ data.total }} 个测验</span>
      <el-select v-model="pageSize" class="page-size" aria-label="每页条数" @change="changePageSize">
        <el-option label="每页 10 条" :value="10" />
        <el-option label="每页 20 条" :value="20" />
        <el-option label="每页 50 条" :value="50" />
      </el-select>
      <el-pagination
        :current-page="page"
        :page-size="pageSize"
        :total="data.total"
        layout="prev, pager, next"
        @current-change="changePage"
      />
    </div>
  </main>
</template>

<style scoped>
.quiz-center {
  min-width: 0;
}

.filter-panel {
  padding: 16px 20px;
}

.quiz-filter {
  margin-bottom: 0;
}

.quiz-filter :deep(.ui-fi) {
  margin: 0;
}

.quiz-grid {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: 16px;
  min-width: 0;
}

.quiz-card {
  display: flex;
  min-width: 0;
  flex-direction: column;
  gap: 12px;
  padding: 16px 18px 14px;
}

.quiz-card.is-loading {
  pointer-events: none;
  opacity: 0.7;
}

.qz-top {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
  min-width: 0;
}

.course-link {
  min-width: 0;
  max-width: 76%;
  justify-content: flex-start;
  font-size: 13px;
}

.course-link :deep(span) {
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.qz-title {
  display: flex;
  align-items: center;
  gap: 10px;
  min-width: 0;
}

.qz-ic {
  display: grid;
  flex: 0 0 auto;
  width: 34px;
  height: 34px;
  place-items: center;
  border-radius: 8px;
  background: var(--elp-primary-soft);
  color: var(--elp-primary);
}

.qz-ic svg {
  width: 18px;
  height: 18px;
}

.qz-kicker {
  display: block;
  color: var(--elp-muted);
  font-size: 11px;
  letter-spacing: 0.5px;
}

.qz-title h2 {
  margin: 2px 0 0;
  color: var(--elp-text);
  font-size: 15px;
  font-weight: 600;
  line-height: 1.5;
  overflow-wrap: anywhere;
}

.qz-stats {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: 8px;
  margin: 0;
  padding: 10px 12px;
  border: 1px solid var(--elp-hairline);
  border-radius: var(--elp-radius-md);
  background: var(--elp-surface-soft);
}

.qz-stats dt {
  color: var(--elp-muted);
  font-size: 12px;
}

.qz-stats dd {
  margin: 4px 0 0;
  color: var(--elp-text);
  font-size: 18px;
  font-weight: 600;
  font-variant-numeric: tabular-nums;
  line-height: 1.35;
  overflow-wrap: anywhere;
}

.qz-stats dd.none {
  color: var(--elp-muted);
  font-size: 15px;
}

.qz-stats small {
  margin-left: 2px;
  color: var(--elp-muted);
  font-size: 12px;
  font-weight: 400;
}

.qz-latest {
  margin: 0;
  color: var(--elp-muted);
  font-size: 12px;
  line-height: 1.6;
}

.qz-ft {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
  margin-top: auto;
  padding-top: 12px;
  border-top: 1px solid var(--elp-hairline-row);
}

.qz-ft .ui-hint {
  margin: 0;
}

.quiz-pagination {
  display: flex;
  align-items: center;
  gap: 10px;
  padding: 14px 0 0;
}

.quiz-pagination .ui-total {
  margin-right: auto;
  color: var(--elp-muted);
  font-size: 13px;
}

.page-size {
  width: 116px;
}

.page-size :deep(.el-select__wrapper) {
  min-height: 28px;
  font-size: 12px;
}

.skeleton-card {
  gap: 10px;
  padding: 16px;
}

.skeleton-line {
  display: block;
  height: 12px;
  border-radius: 4px;
  background: var(--elp-hairline);
}

.skeleton-line.short {
  width: 42%;
}

.skeleton-line.title {
  width: 70%;
  height: 14px;
}

.skeleton-line.medium {
  width: 56%;
}

.skeleton-stats {
  display: block;
  height: 64px;
  border-radius: var(--elp-radius-md);
  background: var(--elp-hairline);
}

.quiz-empty {
  display: grid;
  justify-items: center;
  gap: 10px;
  padding: 48px 24px;
  color: var(--elp-muted);
  text-align: center;
}

.quiz-empty strong {
  color: var(--elp-text);
  font-size: 14px;
  font-weight: 500;
}

.quiz-empty p {
  margin: 0;
  max-width: 520px;
  font-size: 13px;
  line-height: 1.7;
}

@media (max-width: 1100px) {
  .quiz-grid {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }
}

@media (max-width: 760px) {
  .quiz-grid {
    grid-template-columns: minmax(0, 1fr);
  }

  .quiz-filter {
    align-items: stretch;
  }
}
</style>
