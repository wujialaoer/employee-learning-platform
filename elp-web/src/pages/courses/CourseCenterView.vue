<script setup lang="ts">
import { onMounted, reactive, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'

import { loginLocation } from '@/api/auth/redirect'
import { isSessionLost } from '@/api/auth/auth'
import { getCourseCatalog, getCourseCategories } from '@/api/courses/catalog'
import type { CategorySummary, CourseListData, CourseSort } from '@/api/courses/types'
import { describeManagementError } from '@/api/management/courses'
import CourseCard from '@/components/course/CourseCard.vue'
import { useUserStore } from '@/stores/user'

const router = useRouter()
const route = useRoute()
const userStore = useUserStore()
const categories = ref<CategorySummary[]>([])
const courses = ref<CourseListData | null>(null)
const loading = ref(false)
const errorMessage = ref('')
const statusText = ref('正在加载课程中心……')
const filters = reactive({
  keyword: '',
  categoryId: '',
  sort: 'latest' as CourseSort,
})
const page = ref(1)
const pageSize = ref(20)

async function loadCourses(): Promise<void> {
  if (loading.value) return
  loading.value = true
  errorMessage.value = ''
  statusText.value = '正在加载课程中心……'
  try {
    courses.value = await getCourseCatalog({
      keyword: filters.keyword || undefined,
      categoryId: filters.categoryId || undefined,
      sort: filters.sort,
      page: page.value,
      pageSize: pageSize.value,
    })
    statusText.value = `共 ${courses.value.total} 门课程。`
  } catch (error) {
    if (isSessionLost(error)) {
      userStore.clearSession()
      await router.replace(loginLocation('/courses'))
      return
    }
    errorMessage.value = describeManagementError(error).message
    statusText.value = '课程中心加载失败，请重试。'
  } finally {
    loading.value = false
  }
}

async function loadCategories(): Promise<void> {
  try {
    categories.value = await getCourseCategories()
  } catch (error) {
    errorMessage.value = describeManagementError(error).message
  }
}

function applyFilters(): void {
  page.value = 1
  void loadCourses()
}

function selectCategory(categoryId: string): void {
  filters.categoryId = categoryId
  applyFilters()
}

function resetFilters(): void {
  filters.keyword = ''
  filters.categoryId = ''
  filters.sort = 'latest'
  applyFilters()
}

function changePage(value: number): void {
  page.value = value
  void loadCourses()
}

function startLearning(courseId: string): void {
  void router.push(`/courses/${courseId}/learn`)
}

function openDetail(courseId: string): void {
  void router.push(`/courses/${courseId}`)
}

watch(
  () => route.query.keyword,
  (keyword) => {
    if (route.path !== '/courses' || typeof keyword !== 'string') return
    const next = keyword.trim()
    if (filters.keyword === next) return
    filters.keyword = next
    page.value = 1
    void loadCourses()
  },
)

onMounted(() => {
  const keyword = route.query.keyword
  if (typeof keyword === 'string') filters.keyword = keyword.trim()
  void loadCategories()
  void loadCourses()
})
</script>

<template>
  <main class="page-stack course-center">
    <header class="page-heading">
      <div class="page-heading-copy">
        <span class="page-eyebrow">课程学习</span>
        <h1>课程中心</h1>
        <p class="muted">浏览已发布课程，找到适合你的学习内容。</p>
      </div>
      <div class="course-total" aria-label="课程总数">
        <strong>{{ courses?.total ?? '—' }}</strong>
        <span>门课程</span>
      </div>
    </header>

    <section class="filter-panel surface-panel" aria-label="课程筛选">
      <div class="category-filter">
        <span class="filter-label">课程分类</span>
        <div class="category-chips" role="group" aria-label="课程分类">
          <button
            type="button"
            class="category-chip"
            :class="{ active: filters.categoryId === '' }"
            :aria-pressed="filters.categoryId === ''"
            :disabled="loading"
            @click="selectCategory('')"
          >
            全部
          </button>
          <button
            v-for="category in categories"
            :key="category.id"
            type="button"
            class="category-chip"
            :class="{ active: filters.categoryId === category.id }"
            :aria-pressed="filters.categoryId === category.id"
            :disabled="loading"
            @click="selectCategory(category.id)"
          >
            {{ category.name }}
          </button>
        </div>
      </div>

      <el-form class="filter-form" label-position="top" @submit.prevent="applyFilters">
        <div class="filter-row">
          <el-form-item label="关键词" class="keyword-field">
            <el-input
              v-model="filters.keyword"
              name="keyword"
              placeholder="搜索课程标题或简介"
              clearable
            />
          </el-form-item>
          <el-form-item label="排序" class="sort-field">
            <el-select v-model="filters.sort" name="sort" class="full-width">
              <el-option label="最新发布" value="latest" />
              <el-option label="最近学习" value="recentlyLearned" />
              <el-option label="评分" value="rating" />
            </el-select>
          </el-form-item>
          <div class="filter-actions">
            <el-button :disabled="loading" @click="resetFilters">重置</el-button>
            <el-button type="primary" native-type="submit" :loading="loading">筛选</el-button>
          </div>
        </div>
      </el-form>
    </section>

    <p class="page-status" role="status" aria-live="polite">{{ statusText }}</p>
    <el-alert
      v-if="errorMessage"
      class="error-alert"
      type="error"
      :closable="false"
      show-icon
      title="课程中心加载失败"
      :description="errorMessage"
    >
      <el-button type="primary" plain :loading="loading" @click="loadCourses">重新加载</el-button>
    </el-alert>

    <div v-if="loading" class="course-grid skeleton-grid" aria-hidden="true">
      <div v-for="placeholder in 8" :key="placeholder" class="skeleton-card">
        <div class="skeleton-cover"></div>
        <div class="skeleton-body">
          <span class="skeleton-line title"></span>
          <span class="skeleton-line short"></span>
          <span class="skeleton-line"></span>
          <span class="skeleton-line medium"></span>
          <span class="skeleton-actions"></span>
        </div>
      </div>
    </div>
    <div v-else-if="courses && courses.items.length > 0" class="course-grid">
      <CourseCard
        v-for="course in courses.items"
        :key="course.id"
        :course="course"
        @action="startLearning"
        @detail="openDetail"
      />
    </div>
    <div v-else-if="courses && courses.items.length === 0" class="empty-state page-empty">
      <span class="empty-icon" aria-hidden="true">
        <svg viewBox="0 0 24 24">
          <circle cx="10.5" cy="10.5" r="6.5" />
          <path d="m15.5 15.5 4.5 4.5M8 10.5h5" />
        </svg>
      </span>
      <h2>没有找到符合条件的课程</h2>
      <p>可以尝试更换关键词或分类，也可以重置筛选查看全部课程。</p>
      <el-button type="primary" plain @click="resetFilters">重置筛选</el-button>
    </div>

    <div v-if="courses && courses.total > 0" class="table-pagination pagination-wrap">
      <el-pagination
        :current-page="page"
        :page-size="pageSize"
        :total="courses.total"
        layout="prev, pager, next, total"
        @current-change="changePage"
      />
    </div>
  </main>
</template>

<style scoped>
.course-center {
  --el-color-primary: var(--elp-primary, #2563eb);
  --el-text-color-regular: var(--elp-text, #172033);
  --el-border-color: var(--elp-border, #e5eaf2);
  min-width: 0;
  gap: 20px;
}

.page-heading {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 20px;
}

.page-eyebrow {
  display: block;
  margin-bottom: 7px;
  color: var(--elp-primary, #2563eb);
  font-size: 12px;
  font-weight: 700;
  letter-spacing: 2px;
}

.page-heading h1 {
  margin: 0;
  color: var(--elp-navy, #101d3f);
  font-size: 28px;
  line-height: 1.3;
}

.muted,
.page-status {
  margin: 7px 0 0;
  color: var(--elp-muted, #64748b);
  font-size: 13px;
}

.page-status {
  min-height: 20px;
}

.course-total {
  display: flex;
  align-items: baseline;
  gap: 6px;
  flex-shrink: 0;
  padding: 11px 16px;
  border: 1px solid var(--elp-border, #e5eaf2);
  border-radius: calc(var(--elp-radius, 16px) * 0.75);
  background: var(--elp-surface, #fff);
  color: var(--elp-muted, #64748b);
  font-size: 13px;
}

.course-total strong {
  color: var(--elp-primary, #2563eb);
  font-size: 24px;
  line-height: 1;
}

.filter-panel {
  padding: 20px;
}

.category-filter {
  display: grid;
  gap: 10px;
}

.filter-label {
  color: var(--elp-text, #172033);
  font-size: 13px;
  font-weight: 600;
}

.category-chips {
  display: flex;
  gap: 8px;
  overflow-x: auto;
  padding: 2px 2px 5px;
  scrollbar-color: var(--elp-border, #e5eaf2) transparent;
  scrollbar-width: thin;
}

.category-chip {
  flex-shrink: 0;
  padding: 8px 15px;
  border: 1px solid var(--elp-border, #e5eaf2);
  border-radius: 999px;
  background: var(--elp-surface, #fff);
  color: var(--elp-muted, #64748b);
  font-size: 13px;
  cursor: pointer;
  transition: border-color 0.15s ease, background-color 0.15s ease, color 0.15s ease;
}

.category-chip:hover:not(:disabled) {
  border-color: color-mix(in srgb, var(--elp-primary, #2563eb) 35%, var(--elp-border, #e5eaf2));
  color: var(--elp-primary, #2563eb);
}

.category-chip.active {
  border-color: var(--elp-primary, #2563eb);
  background: var(--elp-primary, #2563eb);
  color: var(--elp-surface, #fff);
  font-weight: 600;
}

.category-chip:disabled {
  cursor: not-allowed;
  opacity: 0.65;
}

.category-chip:focus-visible {
  outline: 3px solid color-mix(in srgb, var(--elp-primary, #2563eb) 35%, transparent);
  outline-offset: 2px;
}

.filter-form {
  margin-top: 16px;
}

.filter-row {
  display: flex;
  align-items: flex-end;
  gap: 16px;
}

.keyword-field {
  min-width: 180px;
  flex: 1;
  margin-bottom: 0;
}

.sort-field {
  width: 200px;
  flex-shrink: 0;
  margin-bottom: 0;
}

.filter-actions {
  display: flex;
  gap: 10px;
  flex-shrink: 0;
}

.filter-panel :deep(.el-form-item__label) {
  padding: 0 0 6px;
  color: var(--elp-text, #172033);
  font-size: 13px;
  font-weight: 600;
  line-height: 1.4;
}

.filter-panel :deep(.el-input__wrapper),
.filter-panel :deep(.el-select__wrapper) {
  min-height: 40px;
  border-radius: 10px;
  background: var(--elp-bg, #f5f7fb);
  box-shadow: 0 0 0 1px var(--elp-border, #e5eaf2) inset;
}

.full-width {
  width: 100%;
}

.error-alert {
  border-radius: calc(var(--elp-radius, 16px) * 0.75);
}

.course-grid,
.skeleton-grid {
  display: grid;
  grid-template-columns: repeat(4, minmax(0, 1fr));
  gap: 20px;
}

.skeleton-grid {
  pointer-events: none;
}

.skeleton-card {
  overflow: hidden;
  border: 1px solid var(--elp-border, #e5eaf2);
  border-radius: var(--elp-radius, 16px);
  background: var(--elp-surface, #fff);
}

.skeleton-cover,
.skeleton-line,
.skeleton-actions {
  background: linear-gradient(
    100deg,
    var(--elp-bg, #f5f7fb) 20%,
    color-mix(in srgb, var(--elp-border, #e5eaf2) 55%, var(--elp-surface, #fff)) 45%,
    var(--elp-bg, #f5f7fb) 70%
  );
  background-size: 220% 100%;
  animation: skeleton-shimmer 1.5s ease-in-out infinite;
}

.skeleton-cover {
  aspect-ratio: 16 / 10;
}

.skeleton-body {
  display: grid;
  gap: 11px;
  padding: 16px;
}

.skeleton-line {
  width: 100%;
  height: 12px;
  border-radius: 999px;
}

.skeleton-line.title {
  width: 86%;
  height: 16px;
}

.skeleton-line.short {
  width: 55%;
}

.skeleton-line.medium {
  width: 72%;
}

.skeleton-actions {
  width: 68%;
  height: 32px;
  margin-top: 8px;
  border-radius: 8px;
}

.empty-state {
  display: grid;
  place-items: center;
  gap: 12px;
  padding: 54px 24px;
  border: 1px dashed var(--elp-border, #e5eaf2);
  border-radius: var(--elp-radius, 16px);
  background: var(--elp-surface, #fff);
  text-align: center;
}

.empty-icon {
  display: grid;
  width: 56px;
  height: 56px;
  place-items: center;
  border-radius: 16px;
  background: color-mix(in srgb, var(--elp-primary, #2563eb) 9%, var(--elp-surface, #fff));
  color: var(--elp-primary, #2563eb);
}

.empty-icon svg {
  width: 28px;
  height: 28px;
  fill: none;
  stroke: currentColor;
  stroke-linecap: round;
  stroke-width: 1.6;
}

.empty-state h2 {
  margin: 0;
  color: var(--elp-text, #172033);
  font-size: 18px;
}

.empty-state p {
  max-width: 480px;
  margin: 0;
  color: var(--elp-muted, #64748b);
  font-size: 13px;
  line-height: 1.7;
}

.pagination-wrap {
  --el-color-primary: var(--elp-primary, #2563eb);
  display: flex;
  justify-content: flex-end;
  margin-top: 0;
}

.pagination-wrap :deep(.el-pagination) {
  justify-content: flex-end;
  flex-wrap: wrap;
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
  .course-grid,
  .skeleton-grid {
    grid-template-columns: repeat(3, minmax(0, 1fr));
  }
}

@media (max-width: 820px) {
  .course-grid,
  .skeleton-grid {
    grid-template-columns: repeat(2, minmax(0, 1fr));
    gap: 16px;
  }

  .filter-row {
    flex-wrap: wrap;
  }

  .keyword-field {
    min-width: calc(100% - 216px);
  }

  .filter-actions {
    margin-left: auto;
  }
}

@media (max-width: 560px) {
  .page-heading {
    align-items: flex-start;
  }

  .page-heading h1 {
    font-size: 24px;
  }

  .course-total {
    padding: 9px 12px;
  }

  .course-total strong {
    font-size: 20px;
  }

  .filter-panel {
    padding: 16px;
  }

  .filter-row {
    display: grid;
    grid-template-columns: 1fr;
    gap: 0;
  }

  .keyword-field,
  .sort-field {
    width: 100%;
    min-width: 0;
  }

  .filter-actions {
    justify-content: flex-end;
    margin-top: 14px;
  }

  .course-grid,
  .skeleton-grid {
    grid-template-columns: 1fr;
  }
}

@media (prefers-reduced-motion: reduce) {
  .category-chip,
  .skeleton-cover,
  .skeleton-line,
  .skeleton-actions {
    animation: none;
    transition: none;
  }
}
</style>
