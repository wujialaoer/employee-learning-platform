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
        <span class="page-eyebrow">学习评估</span>
        <h1>测验中心</h1>
        <p class="muted">选做测验用于检验学习成果，不设必过分数，不影响课程学习状态。</p>
      </div>
      <div class="page-actions">
        <el-button :loading="loading" @click="loadQuizzes">刷新</el-button>
      </div>
    </header>

    <section class="filter-panel filter-card surface-panel" aria-labelledby="quiz-filter-title">
      <div class="panel-heading">
        <div>
          <h2 id="quiz-filter-title">筛选测验</h2>
          <p>按课程、关键词和作答状态查找选做测验。</p>
        </div>
      </div>
      <el-form label-position="top" @submit.prevent="applyFilters">
        <div class="filter-grid">
          <el-form-item label="课程或测验关键词">
            <el-input v-model="filters.keyword" name="keyword" clearable placeholder="输入关键词" />
          </el-form-item>
          <el-form-item label="课程 ID">
            <el-input v-model="filters.courseId" name="courseId" clearable placeholder="可选" />
          </el-form-item>
          <el-form-item label="作答状态">
            <el-select v-model="filters.answered" name="answered" class="full-width">
              <el-option label="全部状态" value="" />
              <el-option label="未作答" value="false" />
              <el-option label="已作答" value="true" />
            </el-select>
          </el-form-item>
        </div>
        <div class="filter-actions">
          <el-button :disabled="loading" @click="resetFilters">重置</el-button>
          <el-button type="primary" native-type="submit" :loading="loading">筛选</el-button>
        </div>
      </el-form>
    </section>

    <p class="page-status status" role="status" aria-live="polite">{{ statusText }}</p>
    <el-alert
      v-if="errorMessage"
      class="error-alert"
      type="error"
      :closable="false"
      show-icon
      title="测验中心加载失败"
      :description="errorMessage"
    >
      <el-button type="primary" plain :loading="loading" @click="loadQuizzes">重新加载</el-button>
    </el-alert>

    <div v-if="loading && !data" class="quiz-grid skeleton-grid" aria-hidden="true">
      <div v-for="placeholder in 6" :key="placeholder" class="skeleton-card surface-panel">
        <div class="skeleton-card-top">
          <span class="skeleton-line short"></span>
          <span class="skeleton-pill"></span>
        </div>
        <span class="skeleton-line title"></span>
        <span class="skeleton-line medium"></span>
        <span class="skeleton-stats"></span>
        <span class="skeleton-line"></span>
        <span class="skeleton-actions"></span>
      </div>
    </div>

    <div v-else-if="data && data.items.length === 0" class="page-empty quiz-empty">
      <span class="empty-icon" aria-hidden="true">
        <svg viewBox="0 0 24 24">
          <circle cx="10.5" cy="10.5" r="6.5" />
          <path d="m15.5 15.5 4.5 4.5M8 10.5h5" />
        </svg>
      </span>
      <strong>暂无符合条件的选做测验</strong>
      <p>可以调整关键词、课程 ID 或作答状态后重新筛选。</p>
      <el-button type="primary" plain :disabled="loading" @click="resetFilters">重置筛选</el-button>
    </div>

    <section v-else-if="data" class="quiz-grid" :aria-busy="loading" aria-label="可用测验列表">
      <article
        v-for="item in data.items"
        :key="item.course.id"
        class="quiz-card surface-panel"
        :class="{ 'is-loading': loading }"
      >
        <div class="quiz-card-top">
          <el-button
            class="course-link"
            link
            type="primary"
            :disabled="loading"
            @click="router.push(`/courses/${encodeURIComponent(item.course.id)}`)"
          >
            {{ item.course.title }}
          </el-button>
          <el-tag :type="item.answered ? 'primary' : 'info'" effect="plain" size="small">
            {{ item.answered ? '已作答' : '未作答' }}
          </el-tag>
        </div>

        <div class="quiz-title-row">
          <span class="quiz-icon" aria-hidden="true">
            <svg viewBox="0 0 24 24">
              <path d="M9 4h6M8 6H6.5A1.5 1.5 0 0 0 5 7.5v12A1.5 1.5 0 0 0 6.5 21h11a1.5 1.5 0 0 0 1.5-1.5v-12A1.5 1.5 0 0 0 17.5 6H16M9 3h6v4H9V3Z" />
              <path d="m8.5 13 2 2 4.5-4.5" />
            </svg>
          </span>
          <div class="quiz-title-copy">
            <span class="quiz-kicker">课程选做测验</span>
            <h2>{{ item.quiz.title }}</h2>
          </div>
        </div>

        <dl class="quiz-stats">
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
            <dd :class="{ 'no-score': !item.latestAttempt }">
              {{ item.latestAttempt ? `${item.latestAttempt.score} / ${item.latestAttempt.totalScore}` : '暂无' }}
              <small v-if="item.latestAttempt">分</small>
            </dd>
          </div>
        </dl>

        <p class="latest-submitted">
          <svg viewBox="0 0 24 24" aria-hidden="true">
            <circle cx="12" cy="12" r="9" />
            <path d="M12 7v5l3 2" />
          </svg>
          <span v-if="item.latestAttempt">最近交卷：{{ formatDateTime(item.latestAttempt.submittedAt) }}</span>
          <span v-else>完成作答后可查看成绩与所选答案。</span>
        </p>

        <div class="quiz-card-footer">
          <span class="optional-note">选做 · 不影响学习状态</span>
          <el-button type="primary" :disabled="loading" @click="openAttempt(item)">
            {{ actionLabels[item.action] }}
          </el-button>
        </div>
      </article>
    </section>

    <div v-if="data && data.total > 0" class="table-pagination quiz-pagination">
      <el-select v-model="pageSize" class="page-size" aria-label="每页条数" @change="changePageSize">
        <el-option label="每页 10 条" :value="10" />
        <el-option label="每页 20 条" :value="20" />
        <el-option label="每页 50 条" :value="50" />
      </el-select>
      <el-pagination
        :current-page="page"
        :page-size="pageSize"
        :total="data.total"
        layout="prev, pager, next, total"
        @current-change="changePage"
      />
    </div>
  </main>
</template>

<style scoped>
.quiz-center {
  min-width: 0;
}

.page-eyebrow,
.quiz-kicker {
  display: block;
  color: var(--elp-primary);
  font-size: 11px;
  font-weight: 700;
  letter-spacing: 0.12em;
}

.page-eyebrow {
  margin-bottom: 7px;
  letter-spacing: 0.16em;
}

.filter-panel {
  padding: 20px;
}

.filter-panel .panel-heading {
  margin-bottom: 16px;
}

.filter-grid {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: 0 16px;
}

.filter-grid :deep(.el-form-item) {
  min-width: 0;
  margin-bottom: 0;
}

.filter-grid :deep(.el-form-item__label) {
  padding: 0 0 6px;
}

.filter-actions {
  display: flex;
  flex-wrap: wrap;
  justify-content: flex-end;
  gap: 10px;
  margin-top: 18px;
}

.full-width {
  width: 100%;
}

.page-status {
  min-height: 20px;
  margin: 0;
  color: var(--elp-muted);
  font-size: 13px;
}

.error-alert {
  border-radius: 12px;
}

.quiz-grid {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: 20px;
  min-width: 0;
}

.quiz-card {
  display: flex;
  min-width: 0;
  flex-direction: column;
  gap: 18px;
  padding: 22px;
  transition: border-color 0.18s ease, box-shadow 0.18s ease, transform 0.18s ease;
}

.quiz-card:hover {
  border-color: #c7d7f5;
  box-shadow: 0 12px 28px rgb(15 23 42 / 8%);
  transform: translateY(-2px);
}

.quiz-card.is-loading {
  pointer-events: none;
  opacity: 0.68;
}

.quiz-card-top,
.quiz-title-row,
.latest-submitted,
.quiz-card-footer {
  display: flex;
  align-items: center;
}

.quiz-card-top {
  justify-content: space-between;
  gap: 12px;
  min-width: 0;
}

.course-link {
  min-width: 0;
  max-width: 76%;
  justify-content: flex-start;
}

.course-link :deep(span) {
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.quiz-card-top .el-tag {
  flex: 0 0 auto;
}

.quiz-title-row {
  align-items: flex-start;
  gap: 13px;
  min-width: 0;
}

.quiz-icon,
.empty-icon {
  display: grid;
  flex: 0 0 auto;
  place-items: center;
  border-radius: 13px;
  background: var(--elp-primary-soft);
  color: var(--elp-primary-dark);
}

.quiz-icon {
  width: 44px;
  height: 44px;
}

.quiz-icon svg,
.empty-icon svg,
.latest-submitted svg {
  fill: none;
  stroke: currentColor;
  stroke-linecap: round;
  stroke-linejoin: round;
  stroke-width: 1.7;
}

.quiz-icon svg {
  width: 23px;
  height: 23px;
}

.quiz-title-copy {
  min-width: 0;
}

.quiz-title-copy h2 {
  margin: 5px 0 0;
  color: var(--elp-navy);
  font-size: 20px;
  line-height: 1.4;
  overflow-wrap: anywhere;
}

.quiz-stats {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: 1px;
  margin: 0;
  overflow: hidden;
  border: 1px solid var(--elp-border);
  border-radius: 12px;
  background: var(--elp-border);
}

.quiz-stats > div {
  min-width: 0;
  padding: 13px 12px;
  background: var(--elp-surface-soft);
}

.quiz-stats dt {
  color: var(--elp-muted);
  font-size: 11px;
}

.quiz-stats dd {
  margin: 6px 0 0;
  color: var(--elp-text);
  font-size: 17px;
  font-weight: 700;
  line-height: 1.35;
  overflow-wrap: anywhere;
}

.quiz-stats dd.no-score {
  color: var(--elp-muted);
  font-size: 14px;
  font-weight: 500;
}

.quiz-stats small {
  margin-left: 3px;
  color: var(--elp-muted);
  font-size: 11px;
  font-weight: 500;
}

.latest-submitted {
  align-items: flex-start;
  gap: 7px;
  margin: 0;
  color: var(--elp-muted);
  font-size: 12px;
  line-height: 1.6;
}

.latest-submitted svg {
  flex: 0 0 auto;
  width: 15px;
  height: 15px;
  margin-top: 1px;
}

.quiz-card-footer {
  justify-content: space-between;
  gap: 12px;
  margin-top: auto;
  padding-top: 16px;
  border-top: 1px solid var(--elp-border);
}

.optional-note {
  color: var(--elp-muted);
  font-size: 11px;
}

.quiz-empty {
  grid-column: 1 / -1;
}

.empty-icon {
  width: 56px;
  height: 56px;
  border-radius: 16px;
}

.empty-icon svg {
  width: 28px;
  height: 28px;
}

.skeleton-grid {
  pointer-events: none;
}

.skeleton-card {
  display: grid;
  gap: 16px;
  min-height: 330px;
  padding: 22px;
}

.skeleton-card-top {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 16px;
}

.skeleton-line,
.skeleton-pill,
.skeleton-stats,
.skeleton-actions {
  display: block;
  border-radius: 999px;
  background: linear-gradient(
    100deg,
    var(--elp-bg) 20%,
    color-mix(in srgb, var(--elp-border) 55%, var(--elp-surface)) 45%,
    var(--elp-bg) 70%
  );
  background-size: 220% 100%;
  animation: skeleton-shimmer 1.5s ease-in-out infinite;
}

.skeleton-line {
  width: 100%;
  height: 12px;
}

.skeleton-line.short {
  width: 42%;
}

.skeleton-line.title {
  width: 78%;
  height: 20px;
}

.skeleton-line.medium {
  width: 62%;
}

.skeleton-pill {
  width: 58px;
  height: 22px;
}

.skeleton-stats {
  height: 74px;
  border-radius: 12px;
}

.skeleton-actions {
  width: 46%;
  height: 34px;
  margin-top: auto;
  border-radius: 10px;
}

.quiz-pagination {
  align-items: center;
  justify-content: flex-end;
}

.page-size {
  width: 150px;
}

.quiz-pagination :deep(.el-pagination) {
  flex-wrap: wrap;
  justify-content: flex-end;
  gap: 8px 4px;
}

@keyframes skeleton-shimmer {
  0% {
    background-position: 100% 0;
  }
  100% {
    background-position: -100% 0;
  }
}

@media (max-width: 1100px) {
  .quiz-grid {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }
}

@media (max-width: 820px) {
  .filter-grid {
    grid-template-columns: 1fr;
    gap: 0;
  }

  .filter-grid :deep(.el-form-item) {
    margin-bottom: 16px;
  }

  .quiz-card-footer {
    align-items: flex-start;
    flex-direction: column;
  }

  .quiz-card-footer .el-button {
    width: 100%;
  }
}

@media (max-width: 680px) {
  .page-heading {
    align-items: flex-start;
    flex-direction: column;
  }

  .page-actions {
    width: 100%;
  }

  .filter-panel {
    padding: 16px;
  }

  .filter-actions {
    justify-content: flex-start;
  }

  .quiz-grid {
    grid-template-columns: 1fr;
  }

  .quiz-pagination {
    align-items: stretch;
    flex-direction: column;
  }

  .page-size {
    width: 100%;
  }

  .quiz-pagination :deep(.el-pagination) {
    justify-content: center;
  }
}

@media (prefers-reduced-motion: reduce) {
  .quiz-card,
  .skeleton-line,
  .skeleton-pill,
  .skeleton-stats,
  .skeleton-actions {
    animation: none;
    transition: none;
  }
}
</style>
