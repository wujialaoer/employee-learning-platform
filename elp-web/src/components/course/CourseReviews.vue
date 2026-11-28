<script setup lang="ts">
import { onMounted, ref } from 'vue'

import { createCourseReview, getCourseReviews } from '@/api/reviews'
import type { CreateReviewPayload, ReviewListData } from '@/api/review-types'
import { describeManagementError } from '@/api/management/courses'
import ReviewForm from '@/components/course/ReviewForm.vue'

const props = defineProps<{
  courseId: string
  canReview: boolean
}>()

const reviews = ref<ReviewListData | null>(null)
const loading = ref(false)
const submitting = ref(false)
const errorMessage = ref('')
const statusText = ref('正在加载评价……')
const page = ref(1)
const pageSize = ref(20)
const ratingFilter = ref<number | undefined>(undefined)

async function loadReviews(): Promise<void> {
  if (loading.value) return
  loading.value = true
  errorMessage.value = ''
  statusText.value = '正在加载评价……'
  try {
    reviews.value = await getCourseReviews(props.courseId, {
      rating: ratingFilter.value,
      page: page.value,
      pageSize: pageSize.value,
    })
    statusText.value = `共 ${reviews.value.total} 条公开评价。`
  } catch (error) {
    errorMessage.value = describeManagementError(error).message
    statusText.value = '评价加载失败，请重试。'
  } finally {
    loading.value = false
  }
}

async function submitReview(payload: CreateReviewPayload): Promise<void> {
  if (submitting.value) return
  submitting.value = true
  errorMessage.value = ''
  statusText.value = '正在提交评价……'
  try {
    await createCourseReview(props.courseId, payload)
    statusText.value = '评价提交成功。'
    page.value = 1
    await loadReviews()
  } catch (error) {
    const display = describeManagementError(error)
    if (display.code === 'REVIEW_ALREADY_EXISTS') {
      statusText.value = '你已评价过本课程，已为你刷新本人评价。'
      await loadReviews()
    } else {
      errorMessage.value = display.message
      statusText.value = '评价提交失败，输入内容已保留，请主动重试。'
    }
  } finally {
    submitting.value = false
  }
}

function changePage(value: number): void {
  page.value = value
  void loadReviews()
}

function changeRating(value: number | undefined): void {
  ratingFilter.value = value
  page.value = 1
  void loadReviews()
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

onMounted(() => void loadReviews())
</script>

<template>
  <section class="reviews" aria-labelledby="reviews-title">
    <h2 id="reviews-title">课程评价</h2>
    <p class="status" role="status" aria-live="polite">{{ statusText }}</p>
    <p v-if="errorMessage" class="error" role="alert">{{ errorMessage }}</p>

    <div v-if="reviews" class="summary">
      <strong>{{ reviews.summary.averageRating === null ? '暂无评分' : `${reviews.summary.averageRating} 分` }}</strong>
      <span>{{ reviews.summary.reviewCount }} 条公开评价</span>
      <div class="distribution">
        <span v-for="score in 5" :key="score">{{ score }} 分：{{ reviews.summary.ratingDistribution[String(score)] ?? 0 }}</span>
      </div>
    </div>

    <div v-if="reviews?.myReview" class="my-review">
      <h3>已评价</h3>
      <p>{{ reviews.myReview.rating }} 分 · {{ reviews.myReview.content }}</p>
      <p v-if="reviews.myReview.moderationStatus === 'HIDDEN'" class="muted">该评价当前已隐藏，不在公开列表和评分中展示。</p>
    </div>
    <ReviewForm v-else-if="canReview" :submitting="submitting" @submit="submitReview" />

    <label class="filter">
      评分筛选
      <select :value="ratingFilter" @change="changeRating(($event.target as HTMLSelectElement).value ? Number(($event.target as HTMLSelectElement).value) : undefined)">
        <option value="">全部</option>
        <option v-for="score in 5" :key="score" :value="score">{{ score }} 分</option>
      </select>
    </label>

    <div v-if="loading" class="state">正在加载评价……</div>
    <div v-else-if="reviews && reviews.items.length === 0" class="state">暂无公开评价。</div>
    <article v-for="review in reviews?.items ?? []" :key="review.id" class="review-item">
      <div class="review-heading">
        <strong>{{ review.user.displayName }}</strong>
        <span>{{ review.rating }} 分</span>
        <time>{{ formatTime(review.createdAt) }}</time>
      </div>
      <p class="content">{{ review.content }}</p>
      <p v-if="review.reply" class="reply">讲师回复：{{ review.reply.content }}</p>
    </article>

    <div v-if="reviews && reviews.total > 0" class="pagination">
      <button type="button" :disabled="page <= 1" @click="changePage(page - 1)">上一页</button>
      <span>{{ page }} / {{ reviews.totalPages }}</span>
      <button type="button" :disabled="page >= reviews.totalPages" @click="changePage(page + 1)">下一页</button>
    </div>
  </section>
</template>

<style scoped>
.reviews {
  display: grid;
  gap: 14px;
}

.reviews h2,
.my-review h3 {
  margin: 0;
}

.status,
.muted,
.state {
  margin: 0;
  color: #6b7280;
  font-size: 13px;
}

.error {
  margin: 0;
  color: #b91c1c;
}

.summary {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 10px 16px;
}

.distribution {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
  color: #6b7280;
  font-size: 13px;
}

.my-review,
.review-item {
  display: grid;
  gap: 8px;
  padding: 14px;
  border: 1px solid #e5e7eb;
  border-radius: 8px;
  background: #fff;
}

.my-review p,
.content,
.reply {
  margin: 0;
  white-space: pre-wrap;
}

.reply {
  color: #374151;
}

.review-heading {
  display: flex;
  flex-wrap: wrap;
  gap: 8px 12px;
  color: #6b7280;
  font-size: 13px;
}

.filter {
  display: flex;
  align-items: center;
  gap: 8px;
  font-size: 13px;
}

.state {
  padding: 24px;
  border: 1px dashed #d1d5db;
  border-radius: 8px;
  text-align: center;
}

.pagination {
  display: flex;
  align-items: center;
  justify-content: flex-end;
  gap: 10px;
}

.pagination button {
  padding: 6px 10px;
  border: 1px solid #d1d5db;
  border-radius: 6px;
  background: #fff;
  cursor: pointer;
}
</style>
