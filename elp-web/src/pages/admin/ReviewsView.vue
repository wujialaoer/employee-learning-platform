<script setup lang="ts">
import { onMounted, reactive, ref } from 'vue'

import { getAdminReviews, moderateReview } from '@/api/admin/reviews'
import type { AdminReviewItem, AdminReviewListData } from '@/api/admin/review-types'
import { listCourses } from '@/api/management/courses'
import ModerationDialog from '@/components/review/ModerationDialog.vue'

const reviews = ref<AdminReviewListData | null>(null)
const courseOptions = ref<Array<{ id: string; title: string }>>([])
const loading = ref(false)
const submitting = ref(false)
const errorMessage = ref('')
const statusText = ref('正在加载评价……')
const filters = reactive({
  keyword: '',
  courseId: '',
  rating: '',
  moderationStatus: '',
  createdFrom: '',
  createdTo: '',
})
const page = ref(1)
const pageSize = ref(20)
const dialog = ref<{ review: AdminReviewItem; action: 'HIDE' | 'RESTORE'; key: string } | null>(null)

function newKey(): string {
  return typeof globalThis.crypto?.randomUUID === 'function'
    ? globalThis.crypto.randomUUID()
    : `moderation-${Date.now()}-${Math.random().toString(16).slice(2)}`
}

async function loadReviews(): Promise<void> {
  if (loading.value) return
  loading.value = true
  errorMessage.value = ''
  statusText.value = '正在加载评价……'
  try {
    reviews.value = await getAdminReviews({
      keyword: filters.keyword || undefined,
      courseId: filters.courseId || undefined,
      rating: filters.rating ? Number(filters.rating) : undefined,
      moderationStatus: (filters.moderationStatus || undefined) as 'VISIBLE' | 'HIDDEN' | undefined,
      createdFrom: filters.createdFrom || undefined,
      createdTo: filters.createdTo || undefined,
      page: page.value,
      pageSize: pageSize.value,
    })
    statusText.value = `共 ${reviews.value.total} 条评价。`
  } catch (error) {
    errorMessage.value = error instanceof Error ? error.message : '评价加载失败'
    statusText.value = '评价加载失败，请重试。'
  } finally {
    loading.value = false
  }
}

async function loadCourses(): Promise<void> {
  try {
    const data = await listCourses({ pageSize: 100 })
    courseOptions.value = data.items.map((item) => ({ id: item.courseId, title: item.courseTitle }))
  } catch {
    courseOptions.value = []
  }
}

function applyFilters(): void {
  page.value = 1
  void loadReviews()
}

function changePage(value: number): void {
  page.value = value
  void loadReviews()
}

function openDialog(review: AdminReviewItem, action: 'HIDE' | 'RESTORE'): void {
  dialog.value = { review, action, key: newKey() }
}

async function submitModeration(payload: { action: 'HIDE' | 'RESTORE'; reason: string; version: number }): Promise<void> {
  const current = dialog.value
  if (!current || submitting.value) return
  submitting.value = true
  errorMessage.value = ''
  statusText.value = '正在提交处置……'
  try {
    await moderateReview(current.review.id, payload, current.key)
    dialog.value = null
    statusText.value = '处置已生效。'
    await loadReviews()
  } catch (error) {
    const code = error instanceof Error && 'code' in error ? String(error.code) : ''
    dialog.value = null
    await loadReviews()
    if (code === 'VERSION_CONFLICT') {
      statusText.value = '处置版本已变化，已刷新列表，请重新确认。'
    } else if (code === 'INVALID_STATE_TRANSITION') {
      statusText.value = '评价状态已变化，已刷新列表。'
    } else {
      errorMessage.value = error instanceof Error ? error.message : '处置失败'
      statusText.value = '处置失败，请重试。'
    }
  } finally {
    submitting.value = false
  }
}

function formatTime(value: string): string {
  const date = new Date(value)
  if (Number.isNaN(date.getTime())) return value
  return new Intl.DateTimeFormat('zh-CN', {
    timeZone: 'Asia/Shanghai',
    year: 'numeric',
    month: '2-digit',
    day: '2-digit',
    hour: '2-digit',
    minute: '2-digit',
    hour12: false,
  }).format(date)
}

onMounted(() => {
  void loadCourses()
  void loadReviews()
})
</script>

<template>
  <main class="page-stack admin-reviews">
    <h1>评价处置</h1>
    <p class="muted">隐藏评价不会出现在公开列表、评价数或评分聚合中；不提供物理删除。</p>

    <el-card class="filter-card">
      <el-form label-position="top" @submit.prevent="applyFilters">
        <div class="filter-grid">
          <el-form-item label="关键词">
            <el-input v-model="filters.keyword" placeholder="评价内容或课程标题" clearable />
          </el-form-item>
          <el-form-item label="课程">
            <el-select v-model="filters.courseId" placeholder="全部课程" clearable class="full-width">
              <el-option v-for="course in courseOptions" :key="course.id" :label="course.title" :value="course.id" />
            </el-select>
          </el-form-item>
          <el-form-item label="评分">
            <el-select v-model="filters.rating" placeholder="全部评分" clearable class="full-width">
              <el-option v-for="score in 5" :key="score" :label="`${score} 分`" :value="String(score)" />
            </el-select>
          </el-form-item>
          <el-form-item label="公开状态">
            <el-select v-model="filters.moderationStatus" placeholder="全部" clearable class="full-width">
              <el-option label="公开" value="VISIBLE" />
              <el-option label="隐藏" value="HIDDEN" />
            </el-select>
          </el-form-item>
          <el-form-item label="开始日期">
            <el-input v-model="filters.createdFrom" type="date" />
          </el-form-item>
          <el-form-item label="结束日期">
            <el-input v-model="filters.createdTo" type="date" />
          </el-form-item>
        </div>
        <el-button type="primary" native-type="submit" :loading="loading">筛选</el-button>
      </el-form>
    </el-card>

    <p class="status" role="status" aria-live="polite">{{ statusText }}</p>
    <p v-if="errorMessage" class="error" role="alert">{{ errorMessage }}</p>
    <div v-if="loading" class="state">正在加载评价……</div>
    <div v-else-if="reviews && reviews.items.length === 0" class="state">暂无符合条件的评价。</div>

    <article v-for="review in reviews?.items ?? []" :key="review.id" class="review-card">
      <div class="review-heading">
        <strong>{{ review.user.displayName }}</strong>
        <span>{{ review.rating }} 分</span>
        <el-tag :type="review.moderationStatus === 'HIDDEN' ? 'warning' : 'success'" size="small">
          {{ review.moderationStatus === 'HIDDEN' ? '已隐藏' : '公开' }}
        </el-tag>
        <time>{{ formatTime(review.createdAt) }}</time>
      </div>
      <p class="course-title">{{ review.course.title }}</p>
      <p class="content">{{ review.content }}</p>
      <p class="muted">处置版本：{{ review.moderationVersion }}</p>
      <el-button
        v-if="review.moderationStatus === 'VISIBLE'"
        type="danger"
        size="small"
        @click="openDialog(review, 'HIDE')"
      >隐藏评价</el-button>
      <el-button v-else type="primary" size="small" @click="openDialog(review, 'RESTORE')">恢复评价</el-button>
    </article>

    <el-pagination
      v-if="reviews && reviews.total > 0"
      :current-page="page"
      :page-size="pageSize"
      :total="reviews.total"
      layout="prev, pager, next, total"
      @current-change="changePage"
    />

    <div v-if="dialog" class="dialog-backdrop">
      <ModerationDialog
        :action="dialog.action"
        :version="dialog.review.moderationVersion"
        :submitting="submitting"
        @submit="submitModeration"
        @cancel="dialog = null"
      />
    </div>
  </main>
</template>

<style scoped>
.page-stack {
  display: grid;
  gap: 16px;
  max-width: 1100px;
  margin: 0 auto;
  padding: 24px 18px;
}

.page-stack h1 {
  margin: 0;
}

.muted,
.status,
.state {
  margin: 0;
  color: #6b7280;
  font-size: 13px;
}

.error {
  margin: 0;
  color: #b91c1c;
}

.filter-grid {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: 0 16px;
}

.full-width {
  width: 100%;
}

.state {
  padding: 28px;
  border: 1px dashed #d1d5db;
  border-radius: 8px;
  text-align: center;
}

.review-card {
  display: grid;
  gap: 10px;
  padding: 16px;
  border: 1px solid #e5e7eb;
  border-radius: 8px;
  background: #fff;
}

.review-heading {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 8px 12px;
  color: #6b7280;
  font-size: 13px;
}

.course-title,
.content {
  margin: 0;
}

.content {
  white-space: pre-wrap;
}

.dialog-backdrop {
  position: fixed;
  inset: 0;
  z-index: 2000;
  display: grid;
  place-items: center;
  padding: 20px;
  background: rgb(0 0 0 / 35%);
}

.dialog-backdrop :deep(.moderation-dialog) {
  width: min(520px, 100%);
  padding: 20px;
  border-radius: 10px;
  background: #fff;
}

@media (max-width: 900px) {
  .filter-grid {
    grid-template-columns: 1fr;
  }
}
</style>
