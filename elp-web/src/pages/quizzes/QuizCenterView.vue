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
    <div class="page-heading">
      <div>
        <h1>测验中心</h1>
        <p class="muted">选做测验用于检验学习成果，不设必过分数，不影响课程学习状态。</p>
      </div>
      <el-button :loading="loading" @click="loadQuizzes">刷新</el-button>
    </div>

    <el-card class="filter-card">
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
          <el-button type="primary" native-type="submit" :loading="loading">筛选</el-button>
          <el-button :disabled="loading" @click="resetFilters">重置</el-button>
        </div>
      </el-form>
    </el-card>

    <p class="status" role="status" aria-live="polite">{{ statusText }}</p>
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
    <el-skeleton v-if="loading && !data" :rows="7" animated />
    <el-empty v-else-if="data && data.items.length === 0" description="暂无符合条件的选做测验" />
    <el-table v-else-if="data" :data="data.items" stripe v-loading="loading" aria-label="可用测验列表">
      <el-table-column label="课程" min-width="190">
        <template #default="{ row }">
          <el-button link type="primary" @click="router.push(`/courses/${encodeURIComponent(row.course.id)}`)">
            {{ row.course.title }}
          </el-button>
        </template>
      </el-table-column>
      <el-table-column prop="quiz.title" label="测验" min-width="160" />
      <el-table-column prop="quiz.questionCount" label="题目数量" min-width="100" />
      <el-table-column prop="quiz.totalScore" label="总分" min-width="80" />
      <el-table-column label="最近成绩" min-width="150">
        <template #default="{ row }">
          <span v-if="row.latestAttempt">{{ row.latestAttempt.score }} / {{ row.latestAttempt.totalScore }}</span>
          <span v-else class="muted">暂无</span>
        </template>
      </el-table-column>
      <el-table-column label="最近交卷时间" min-width="175">
        <template #default="{ row }">{{ formatDateTime(row.latestAttempt?.submittedAt ?? null) }}</template>
      </el-table-column>
      <el-table-column label="操作" width="120" fixed="right">
        <template #default="{ row }">
          <el-button type="primary" :disabled="loading" @click="openAttempt(row)">{{ actionLabels[row.action] }}</el-button>
        </template>
      </el-table-column>
    </el-table>

    <div v-if="data && data.total > 0" class="table-footer">
      <el-select v-model="pageSize" class="page-size" @change="changePageSize">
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
.page-stack { display: grid; gap: 18px; max-width: 1320px; margin: 0 auto; padding: 24px 18px; }
.page-heading, .filter-actions, .table-footer { display: flex; flex-wrap: wrap; align-items: center; justify-content: space-between; gap: 12px; }
.page-heading h1 { margin: 0; }
.muted, .status { margin: 0; color: #6b7280; font-size: 13px; }
.filter-grid { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 0 16px; }
.filter-actions { justify-content: flex-start; }
.full-width { width: 100%; }
.page-size { width: 150px; }
@media (max-width: 900px) { .filter-grid { grid-template-columns: 1fr; } }
</style>
