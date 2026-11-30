<script setup lang="ts">
import { computed, onBeforeUnmount, ref, watch } from 'vue'

import { getCourseRating, saveCourseRating } from '@/api/ratings'
import type { RatingData } from '@/api/rating-types'
import RatingForm from '@/components/course/RatingForm.vue'

const props = withDefaults(
  defineProps<{
    courseId: string
    canRate: boolean
    compact?: boolean
  }>(),
  { compact: false },
)

const rating = ref<RatingData | null>(null)
const loading = ref(false)
const submitting = ref(false)
const errorMessage = ref('')
const statusText = ref('正在加载评分……')
let generation = 0
let active = true

const roundedRating = computed(() => Math.round(rating.value?.summary.averageRating ?? 0))
const distribution = computed(() =>
  Array.from({ length: 10 }, (_, index) => 10 - index).map((score) => {
    const count = rating.value?.summary.ratingDistribution[String(score)] ?? 0
    const total = rating.value?.summary.ratingCount ?? 0
    return { score, count, share: total > 0 ? Math.round((count / total) * 100) : 0 }
  }),
)

async function loadRating(): Promise<void> {
  const currentGeneration = ++generation
  const courseId = props.courseId
  loading.value = true
  errorMessage.value = ''
  statusText.value = '正在加载评分……'
  try {
    const data = await getCourseRating(courseId)
    if (!active || currentGeneration !== generation || props.courseId !== courseId) return
    rating.value = data
    statusText.value = data.myRating === null ? '尚未评分。' : `我的评分：${data.myRating} 分，不可修改。`
  } catch (error) {
    if (!active || currentGeneration !== generation || props.courseId !== courseId) return
    errorMessage.value = error instanceof Error ? error.message : '评分加载失败'
    statusText.value = '评分加载失败，请重试。'
  } finally {
    if (active && currentGeneration === generation) loading.value = false
  }
}

async function submit(value: number): Promise<void> {
  if (submitting.value) return
  const courseId = props.courseId
  submitting.value = true
  errorMessage.value = ''
  statusText.value = '正在保存评分……'
  try {
    const data = await saveCourseRating(courseId, value)
    if (!active || props.courseId !== courseId) return
    rating.value = data
    statusText.value = `评分已提交：${value} 分，不可修改。`
  } catch (error) {
    if (!active || props.courseId !== courseId) return
    errorMessage.value = error instanceof Error ? error.message : '评分保存失败'
    statusText.value = '评分提交失败，请重试。'
  } finally {
    if (active) submitting.value = false
  }
}

watch(() => props.courseId, () => void loadRating(), { immediate: true })
onBeforeUnmount(() => {
  active = false
  generation += 1
})
</script>

<template>
  <section class="rating-panel" :class="{ compact }" aria-labelledby="course-rating-title">
    <header class="panel-heading">
      <div>
        <h2 id="course-rating-title">课程评分</h2>
        <p v-if="!compact">每人每门课程仅可评分一次，评分与评论相互独立。</p>
      </div>
      <span v-if="rating" class="result-count">{{ rating.summary.ratingCount }} 人评分</span>
    </header>

    <p class="status" role="status" aria-live="polite">{{ statusText }}</p>
    <p v-if="errorMessage" class="error" role="alert">{{ errorMessage }}</p>

    <div v-if="rating" class="rating-layout">
      <div class="rating-overview">
        <div class="average-line">
          <span class="stars" aria-hidden="true">
            <span
              v-for="score in 10"
              :key="score"
              :class="{ filled: rating.summary.averageRating !== null && score <= roundedRating }"
            >★</span>
          </span>
          <strong>{{ rating.summary.averageRating === null ? '暂无评分' : `${rating.summary.averageRating} 分` }}</strong>
        </div>
        <p>{{ rating.summary.ratingCount }} 人评分</p>
      </div>
      <div v-if="!compact" class="distribution" aria-label="评分分布">
        <div v-for="item in distribution" :key="item.score" class="distribution-row">
          <span>{{ item.score }} 分</span>
          <span class="track" aria-hidden="true"><span :style="{ width: `${item.share}%` }"></span></span>
          <span>{{ item.count }}</span>
        </div>
      </div>
    </div>

    <RatingForm
      v-if="canRate && rating && rating.myRating === null"
      :initial-rating="0"
      :submitting="submitting"
      :disabled="loading"
      @submit="submit"
    />
    <p v-else-if="rating?.myRating !== null && rating" class="my-rating">
      我的评分：{{ rating.myRating }} 分（不可修改）
    </p>
  </section>
</template>

<style scoped>
.rating-panel {
  display: grid;
  gap: 16px;
}

.panel-heading {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 16px;
}

h2,
p {
  margin-top: 0;
}

.panel-heading p {
  margin-bottom: 0;
  color: var(--elp-muted);
  font-size: 13px;
}

.result-count,
.status,
.my-rating {
  color: var(--elp-muted);
  font-size: 13px;
}

.error {
  color: var(--elp-danger);
}

.rating-layout {
  display: grid;
  grid-template-columns: minmax(220px, 0.45fr) minmax(0, 1fr);
  gap: 24px;
  align-items: center;
}

.average-line {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 8px;
}

.stars {
  color: #e2e8f0;
  font-size: 18px;
  letter-spacing: 1px;
}

.stars .filled {
  color: #f59e0b;
}

.average-line strong {
  color: var(--elp-navy);
  font-size: 22px;
}

.rating-overview p {
  margin: 6px 0 0;
  color: var(--elp-muted);
  font-size: 12px;
}

.distribution {
  display: grid;
  gap: 7px;
}

.distribution-row {
  display: grid;
  grid-template-columns: 34px minmax(0, 1fr) 30px;
  gap: 8px;
  align-items: center;
  color: var(--elp-muted);
  font-size: 12px;
}

.track {
  height: 7px;
  overflow: hidden;
  border-radius: 999px;
  background: var(--elp-surface-soft);
}

.track span {
  display: block;
  height: 100%;
  border-radius: inherit;
  background: var(--elp-primary);
}

.compact {
  gap: 10px;
}

.compact .panel-heading h2 {
  margin: 0;
  font-size: 15px;
}

.compact .stars {
  font-size: 15px;
  letter-spacing: 0;
}

.compact .average-line strong {
  font-size: 16px;
}

.compact .rating-layout {
  display: block;
}

.compact .rating-form {
  gap: 8px;
}

@media (max-width: 640px) {
  .panel-heading,
  .rating-layout {
    grid-template-columns: 1fr;
  }

  .panel-heading {
    flex-direction: column;
  }
}
</style>
