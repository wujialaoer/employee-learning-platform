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
  <main class="course-center">
    <header class="page-heading">
      <div class="page-heading-copy">
        <h1>课程中心</h1>
        <p class="muted">浏览企业已发布课程，按分类筛选、关键词搜索或排序。</p>
      </div>
      <span class="course-total" aria-label="课程总数">{{ courses?.total ?? '—' }} 门课程</span>
    </header>

    <section class="ui-card filter-panel" aria-label="课程筛选">
      <el-form class="ui-card-b ui-fbar filter-bar" @submit.prevent="applyFilters">
        <div class="ui-fi">
          分类
          <div class="ui-chips" role="group" aria-label="课程分类">
            <button
              type="button"
              class="ui-chip"
              :class="{ on: filters.categoryId === '' }"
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
              class="ui-chip"
              :class="{ on: filters.categoryId === category.id }"
              :aria-pressed="filters.categoryId === category.id"
              :disabled="loading"
              @click="selectCategory(category.id)"
            >
              {{ category.name }}
            </button>
          </div>
        </div>

        <div class="ui-sp"></div>

        <div class="ui-filter-actions">
          <el-form-item prop="keyword" class="keyword">
            <el-input
              v-model="filters.keyword"
              name="keyword"
              aria-label="关键词"
              placeholder="搜索课程标题或简介"
              clearable
            />
          </el-form-item>
          <el-form-item prop="sort" class="sort">
            <el-select v-model="filters.sort" name="sort" aria-label="排序">
              <el-option label="最新发布" value="latest" />
              <el-option label="最近学习" value="recentlyLearned" />
              <el-option label="评分" value="rating" />
            </el-select>
          </el-form-item>
          <el-button :disabled="loading" @click="resetFilters">重置</el-button>
          <el-button type="primary" native-type="submit" :loading="loading">筛选</el-button>
        </div>
      </el-form>
    </section>

    <p class="sr-only" role="status" aria-live="polite">{{ statusText }}</p>
    <el-alert
      v-if="errorMessage"
      type="error"
      :closable="false"
      show-icon
      title="课程中心加载失败"
      :description="errorMessage"
    >
      <el-button type="primary" plain :loading="loading" @click="loadCourses">重新加载</el-button>
    </el-alert>

    <div v-if="loading" class="ui-grid-c ui-skeleton-grid" aria-hidden="true">
      <div v-for="placeholder in 8" :key="placeholder" class="ui-course ui-skeleton-card">
        <div class="ui-cv"></div>
        <div class="ui-skeleton-body">
          <span class="ui-skeleton-line title"></span>
          <span class="ui-skeleton-line short"></span>
          <span class="ui-skeleton-line"></span>
          <span class="ui-skeleton-line medium"></span>
        </div>
      </div>
    </div>
    <div v-else-if="courses && courses.items.length > 0" class="ui-grid-c">
      <CourseCard
        v-for="course in courses.items"
        :key="course.id"
        :course="course"
        @action="startLearning"
        @detail="openDetail"
      />
    </div>
    <div v-else-if="courses && courses.items.length === 0" class="ui-empty ui-empty-state">
      <strong>没有找到符合条件的课程</strong>
      <p>可以尝试更换关键词或分类，也可以重置筛选查看全部课程。</p>
      <el-button @click="resetFilters">重置筛选</el-button>
    </div>

    <div v-if="courses && courses.total > 0" class="ui-pager table-pagination">
      <span class="ui-total">共 {{ courses.total }} 门课程</span>
      <el-pagination
        :current-page="page"
        :page-size="pageSize"
        :total="courses.total"
        layout="prev, pager, next"
        @current-change="changePage"
      />
    </div>
  </main>
</template>
<style scoped>
/* 设计稿 05-课程中心：页头计数 + 胶囊分类 + 搜索/排序/重置/筛选 + 4 列课程卡片 */
.course-center {
  min-width: 0;
}

.course-center > * + * {
  margin-top: 16px;
}

.course-total {
  flex: 0 0 auto;
  color: var(--elp-muted);
  font-size: 13px;
}

@media (max-width: 760px) {
  .page-heading {
    align-items: flex-start;
    flex-direction: column;
  }

  .filter-bar {
    align-items: flex-start;
    flex-direction: column;
  }

  .filter-bar .ui-sp,
  .ui-filter-actions {
    margin-left: 0;
  }

  .ui-filter-actions {
    flex-wrap: wrap;
  }

  .ui-filter-actions .keyword .el-input,
  .ui-filter-actions .sort .el-select {
    width: 100%;
  }

  .table-pagination {
    flex-wrap: wrap;
  }
}
</style>
