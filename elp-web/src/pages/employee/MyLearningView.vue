<script setup lang="ts">
import { onBeforeUnmount, onMounted, reactive, ref } from 'vue'
import { useRouter } from 'vue-router'

import { getCourseCategories } from '@/api/courses/catalog'
import type { CategorySummary } from '@/api/courses/types'
import { getMyLearning } from '@/api/learning/dashboard'
import type { MyLearningListData } from '@/api/learning/types'
import { describeManagementError } from '@/api/management/courses'
import LearningCourseCard from '@/components/course/LearningCourseCard.vue'
import { useSessionGuard } from '@/composables/useSessionGuard'

const router = useRouter()
const { handleSessionLost } = useSessionGuard()
const categories = ref<CategorySummary[]>([])
const learning = ref<MyLearningListData | null>(null)
const loading = ref(false)
const errorMessage = ref('')
const statusText = ref('正在加载我的学习……')
const filters = reactive({
  tab: 'learning' as 'learning' | 'completed',
  keyword: '',
  categoryId: '',
  sort: 'recent_desc' as 'recent_desc' | 'recent_asc',
})
const page = ref(1)
const pageSize = ref(20)
let loadGeneration = 0

async function loadLearning(): Promise<void> {
  const generation = ++loadGeneration
  const query = {
    tab: filters.tab,
    keyword: filters.keyword || undefined,
    categoryId: filters.categoryId || undefined,
    sort: filters.sort,
    page: page.value,
    pageSize: pageSize.value,
  }
  loading.value = true
  errorMessage.value = ''
  statusText.value = '正在加载我的学习……'
  try {
    const data = await getMyLearning(query)
    if (generation !== loadGeneration) return
    learning.value = data
    statusText.value = `共 ${data.total} 门课程。`
  } catch (error) {
    if (generation !== loadGeneration) return
    if (await handleSessionLost(error, '/my-learning')) return
    errorMessage.value = describeManagementError(error).message
    statusText.value = '我的学习加载失败，请重试。'
  } finally {
    if (generation === loadGeneration) loading.value = false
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
  void loadLearning()
}

function selectCategory(categoryId: string): void {
  filters.categoryId = categoryId
  applyFilters()
}

function resetFilters(): void {
  filters.keyword = ''
  filters.categoryId = ''
  filters.sort = 'recent_desc'
  applyFilters()
}

function changeTab(value: 'learning' | 'completed'): void {
  filters.tab = value
  page.value = 1
  void loadLearning()
}

function changePage(value: number): void {
  page.value = value
  void loadLearning()
}

function continueLearning(courseId: string): void {
  void router.push(`/courses/${courseId}/learn`)
}

function openDetail(courseId: string): void {
  void router.push(`/courses/${courseId}`)
}

onBeforeUnmount(() => {
  loadGeneration += 1
})

onMounted(() => {
  void loadCategories()
  void loadLearning()
})
</script>

<template>
  <main class="my-learning">
    <header class="page-heading">
      <div class="page-heading-copy">
        <h1>我的学习</h1>
        <p class="muted">按课程汇总学习状态与已完成视频数；完成状态由服务端计算，不回退。</p>
      </div>
      <span class="course-total" aria-label="课程总数">
        {{ learning?.total ?? '—' }} 门课程
      </span>
    </header>

    <section class="ui-card filter-panel" aria-label="学习筛选">
      <el-form class="ui-card-b ui-fbar filter-bar" @submit.prevent="applyFilters">
        <div class="ui-fi">
          学习状态
          <el-radio-group :model-value="filters.tab" class="state-tabs" @change="changeTab">
            <el-radio-button value="learning">学习中</el-radio-button>
            <el-radio-button value="completed">已完成</el-radio-button>
          </el-radio-group>
        </div>

        <div class="ui-fi categories">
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

        <div class="filter-actions">
          <el-select
            v-model="filters.sort"
            aria-label="排序方式"
            style="width: 156px"
            :disabled="loading"
            @change="applyFilters"
          >
            <el-option label="最近学习（降序）" value="recent_desc" />
            <el-option label="最近学习（升序）" value="recent_asc" />
          </el-select>
          <el-form-item prop="keyword" class="keyword-field">
            <el-input
              v-model="filters.keyword"
              name="keyword"
              aria-label="关键词"
              placeholder="搜索课程标题"
              clearable
            />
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
      title="我的学习加载失败"
      :description="errorMessage"
    >
      <el-button type="primary" plain :loading="loading" @click="loadLearning">重新加载</el-button>
    </el-alert>

    <div v-if="loading" class="ui-grid-c skeleton-grid" aria-hidden="true">
      <div v-for="placeholder in 8" :key="placeholder" class="ui-course skeleton-card">
        <div class="ui-cv"></div>
        <div class="skeleton-body">
          <span class="skeleton-line title"></span>
          <span class="skeleton-line short"></span>
          <span class="skeleton-line medium"></span>
        </div>
      </div>
    </div>
    <div v-else-if="learning && learning.items.length > 0" class="ui-grid-c">
      <LearningCourseCard
        v-for="item in learning.items"
        :key="item.courseId"
        :item="item"
        @action="continueLearning"
        @detail="openDetail"
      />
    </div>
    <div v-else-if="learning && learning.items.length === 0" class="ui-empty empty-state">
      <strong>当前标签下没有课程</strong>
      <p>可以尝试更换关键词或分类，也可以重置筛选查看当前标签的全部课程。</p>
      <el-button @click="resetFilters">重置筛选</el-button>
    </div>

    <div v-if="learning && learning.total > 0" class="ui-pager table-pagination">
      <span class="ui-total">共 {{ learning.total }} 门课程</span>
      <el-pagination
        :current-page="page"
        :page-size="pageSize"
        :total="learning.total"
        layout="prev, pager, next"
        @current-change="changePage"
      />
    </div>

    <p class="ui-hint">
      说明：有效观看仅统计连续正向播放；重复观看可累计。学习完成仅以「已完成视频数 / 有效视频总数」和状态标签表达。
    </p>
  </main>
</template>
<style scoped>
/* 设计稿 04-我的学习：页头计数 + 胶囊筛选条 + 4 列课程卡片 + 分页与说明 */
.my-learning {
  min-width: 0;
}

.course-total {
  flex: 0 0 auto;
  color: var(--elp-muted);
  font-size: 13px;
}

.filter-bar {
  margin-bottom: 0;
}

.state-tabs :deep(.el-radio-button__inner) {
  height: 28px;
  padding: 0 12px;
  border: 1px solid var(--elp-border-control);
  border-radius: 14px;
  background: #fff;
  color: var(--elp-text-secondary);
  font-size: 12px;
  line-height: 26px;
  box-shadow: none;
}

.state-tabs :deep(.el-radio-button.is-active .el-radio-button__inner) {
  border-color: var(--elp-primary-border);
  background: var(--elp-primary-soft);
  color: var(--elp-primary);
  font-weight: 500;
  box-shadow: none;
}

.state-tabs :deep(.el-radio-button__inner:focus-visible) {
  outline-offset: 2px;
}

.filter-actions {
  display: flex;
  align-items: center;
  gap: 10px;
  margin-left: auto;
}

.ui-chip:disabled {
  cursor: progress;
  opacity: 0.6;
}

.ui-chip:focus-visible {
  outline-offset: 2px;
}

.keyword-field {
  margin: 0;
}

.keyword-field :deep(.el-input) {
  width: 220px;
}

.keyword-field :deep(.el-input__wrapper) {
  min-height: 32px;
}

.skeleton-card .ui-cv {
  background: var(--elp-hairline);
}

.skeleton-body {
  display: grid;
  gap: 10px;
  padding: 14px;
}

.skeleton-line {
  display: block;
  height: 12px;
  border-radius: 4px;
  background: var(--elp-hairline);
}

.skeleton-line.title {
  width: 70%;
  height: 14px;
}

.skeleton-line.short {
  width: 45%;
}

.skeleton-line.medium {
  width: 60%;
}

.empty-state p {
  max-width: 520px;
  margin: 0;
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

  .filter-bar .ui-sp {
    display: none;
  }

  .keyword-field,
  .keyword-field :deep(.el-input) {
    width: 100%;
  }

  .table-pagination {
    flex-wrap: wrap;
  }
}
</style>
