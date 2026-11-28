<script setup lang="ts">
import { onMounted, reactive, ref } from 'vue'
import { useRouter } from 'vue-router'

import { loginLocation } from '@/api/auth/redirect'
import { isSessionLost } from '@/api/auth/auth'
import { getCourseCategories } from '@/api/courses/catalog'
import type { CategorySummary } from '@/api/courses/types'
import { getMyLearning } from '@/api/learning/dashboard'
import type { MyLearningListData } from '@/api/learning/types'
import { describeManagementError } from '@/api/management/courses'
import LearningCourseCard from '@/components/course/LearningCourseCard.vue'
import { useUserStore } from '@/stores/user'

const router = useRouter()
const userStore = useUserStore()
const categories = ref<CategorySummary[]>([])
const learning = ref<MyLearningListData | null>(null)
const loading = ref(false)
const errorMessage = ref('')
const statusText = ref('正在加载我的学习……')
const filters = reactive({
  tab: 'learning' as 'learning' | 'completed',
  keyword: '',
  categoryId: '',
})
const page = ref(1)
const pageSize = ref(20)

async function loadLearning(): Promise<void> {
  if (loading.value) return
  loading.value = true
  errorMessage.value = ''
  statusText.value = '正在加载我的学习……'
  try {
    learning.value = await getMyLearning({
      tab: filters.tab,
      keyword: filters.keyword || undefined,
      categoryId: filters.categoryId || undefined,
      page: page.value,
      pageSize: pageSize.value,
    })
    statusText.value = `共 ${learning.value.total} 门课程。`
  } catch (error) {
    if (isSessionLost(error)) {
      userStore.clearSession()
      await router.replace(loginLocation('/my-learning'))
      return
    }
    errorMessage.value = describeManagementError(error).message
    statusText.value = '我的学习加载失败，请重试。'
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
  void loadLearning()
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

onMounted(() => {
  void loadCategories()
  void loadLearning()
})
</script>

<template>
  <main class="page-stack my-learning">
    <h1>我的学习</h1>
    <el-radio-group :model-value="filters.tab" @change="changeTab">
      <el-radio-button value="learning">学习中</el-radio-button>
      <el-radio-button value="completed">已完成</el-radio-button>
    </el-radio-group>

    <el-card class="filter-card">
      <el-form label-position="top" @submit.prevent="applyFilters">
        <div class="filter-grid">
          <el-form-item label="关键词">
            <el-input v-model="filters.keyword" name="keyword" placeholder="课程标题" clearable />
          </el-form-item>
          <el-form-item label="分类">
            <el-select v-model="filters.categoryId" name="categoryId" placeholder="全部分类" clearable class="full-width">
              <el-option v-for="category in categories" :key="category.id" :label="category.name" :value="category.id" />
            </el-select>
          </el-form-item>
        </div>
        <el-button type="primary" native-type="submit" :loading="loading">筛选</el-button>
      </el-form>
    </el-card>

    <p class="page-status" role="status" aria-live="polite">{{ statusText }}</p>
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

    <div v-if="loading" class="state">正在加载课程……</div>
    <div v-else-if="learning && learning.items.length === 0" class="state">当前标签下没有课程。</div>
    <LearningCourseCard
      v-for="item in learning?.items ?? []"
      :key="item.courseId"
      :item="item"
      @action="continueLearning"
      @detail="openDetail"
    />

    <el-pagination
      v-if="learning && learning.total > 0"
      :current-page="page"
      :page-size="pageSize"
      :total="learning.total"
      layout="prev, pager, next, total"
      @current-change="changePage"
    />
  </main>
</template>

<style scoped>
.page-stack {
  display: grid;
  gap: 18px;
  max-width: 1100px;
  margin: 0 auto;
  padding: 24px 18px;
}

.page-stack h1 {
  margin: 0;
}

.filter-grid {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 0 16px;
}

.full-width {
  width: 100%;
}

.page-status,
.state {
  margin: 0;
  color: #6b7280;
  font-size: 14px;
}

.state {
  padding: 32px;
  border: 1px dashed #d1d5db;
  border-radius: 8px;
  text-align: center;
}

@media (max-width: 720px) {
  .filter-grid {
    grid-template-columns: 1fr;
  }
}
</style>
