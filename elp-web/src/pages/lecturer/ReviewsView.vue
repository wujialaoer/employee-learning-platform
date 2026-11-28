<script setup lang="ts">
import { onMounted, reactive, ref } from 'vue'

import { listCourses } from '@/api/management/courses'
import { getManagementReviews, putReviewReply } from '@/api/management/reviews'
import type { ManagementReviewItem, ManagementReviewListData } from '@/api/management/review-types'
import ReplyEditor from '@/components/review/ReplyEditor.vue'

const reviews = ref<ManagementReviewListData | null>(null)
const courseOptions = ref<Array<{ id: string; title: string }>>([])
const loading = ref(false)
const submitting = ref(false)
const errorMessage = ref('')
const statusText = ref('正在加载评价……')
const editingId = ref('')
const filters = reactive({
  courseId: '',
  rating: '',
  replied: '',
  createdFrom: '',
  createdTo: '',
})
const page = ref(1)
const pageSize = ref(20)

async function loadReviews(): Promise<void> {
  if (loading.value) return
  loading.value = true
  errorMessage.value = ''
  statusText.value = '正在加载评价……'
  try {
    reviews.value = await getManagementReviews({
      courseId: filters.courseId || undefined,
      rating: filters.rating ? Number(filters.rating) : undefined,
      replied: filters.replied === '' ? undefined : filters.replied === 'true',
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

function edit(review: ManagementReviewItem): void {
  editingId.value = review.id
  statusText.value = '正在编辑回复。'
}

async function save(review: ManagementReviewItem, payload: { content: string; version: number }): Promise<void> {
  if (submitting.value) return
  submitting.value = true
  errorMessage.value = ''
  statusText.value = '正在保存回复……'
  try {
    await putReviewReply(review.id, payload)
    editingId.value = ''
    statusText.value = '回复已保存。'
    await loadReviews()
  } catch (error) {
    const code = error instanceof Error && 'code' in error ? String(error.code) : ''
    if (code === 'VERSION_CONFLICT') {
      await loadReviews()
      statusText.value = '回复版本已变化，已加载最新数据，请确认后再保存。'
    } else {
      errorMessage.value = error instanceof Error ? error.message : '回复保存失败'
      statusText.value = '回复保存失败，草稿已保留，请主动重试。'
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
  <main class="page-stack reviews-page">
    <h1>评价管理</h1>
    <p class="muted">仅显示本人课程评价；隐藏评价仍可回复，但不会在学员端公开。</p>

    <el-card class="filter-card">
      <el-form label-position="top" @submit.prevent="applyFilters">
        <div class="filter-grid">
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
          <el-form-item label="回复状态">
            <el-select v-model="filters.replied" placeholder="全部" clearable class="full-width">
              <el-option label="已回复" value="true" />
              <el-option label="未回复" value="false" />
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
        <el-tag v-if="review.moderationStatus === 'HIDDEN'" type="warning" size="small">已隐藏</el-tag>
        <time>{{ formatTime(review.createdAt) }}</time>
      </div>
      <p class="course-title">{{ review.course.title }}</p>
      <p class="content">{{ review.content }}</p>
      <p v-if="review.reply" class="reply">讲师回复：{{ review.reply.content }}（版本 {{ review.reply.version }}）</p>
      <ReplyEditor
        v-if="editingId === review.id"
        :content="review.reply?.content ?? ''"
        :version="review.reply?.version ?? 0"
        :submitting="submitting"
        @save="save(review, $event)"
        @cancel="editingId = ''"
      />
      <el-button v-else type="primary" size="small" @click="edit(review)">{{ review.reply ? '编辑回复' : '回复' }}</el-button>
    </article>

    <el-pagination
      v-if="reviews && reviews.total > 0"
      :current-page="page"
      :page-size="pageSize"
      :total="reviews.total"
      layout="prev, pager, next, total"
      @current-change="changePage"
    />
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
.content,
.reply {
  margin: 0;
}

.content,
.reply {
  white-space: pre-wrap;
}

.reply {
  color: #374151;
}

@media (max-width: 900px) {
  .filter-grid {
    grid-template-columns: 1fr;
  }
}
</style>
