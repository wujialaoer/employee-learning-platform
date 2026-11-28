<script setup lang="ts">
import { onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'

import { loginLocation } from '@/api/auth/redirect'
import { isSessionLost } from '@/api/auth/auth'
import { getLearningDashboard } from '@/api/learning/dashboard'
import type { LearningDashboardData } from '@/api/learning/types'
import { describeManagementError } from '@/api/management/courses'
import LearningCourseCard from '@/components/course/LearningCourseCard.vue'
import { useUserStore } from '@/stores/user'

const router = useRouter()
const userStore = useUserStore()
const dashboard = ref<LearningDashboardData | null>(null)
const loading = ref(false)
const errorMessage = ref('')
const statusText = ref('正在加载学习工作台……')

async function loadDashboard(): Promise<void> {
  if (loading.value) return
  loading.value = true
  errorMessage.value = ''
  statusText.value = '正在加载学习工作台……'
  try {
    dashboard.value = await getLearningDashboard()
    statusText.value = '学习工作台已加载。'
  } catch (error) {
    if (isSessionLost(error)) {
      userStore.clearSession()
      await router.replace(loginLocation('/employee/dashboard'))
      return
    }
    errorMessage.value = describeManagementError(error).message
    statusText.value = '学习工作台加载失败，请重试。'
  } finally {
    loading.value = false
  }
}

function continueLearning(courseId: string): void {
  void router.push(`/courses/${courseId}/learn`)
}

function openDetail(courseId: string): void {
  void router.push(`/courses/${courseId}`)
}

function goCenter(): void {
  void router.push('/courses')
}

function goMyLearning(): void {
  void router.push('/my-learning')
}

function goQuizCenter(): void {
  void router.push('/quizzes')
}

onMounted(() => {
  void loadDashboard()
})
</script>

<template>
  <main class="page-stack learning-dashboard">
    <div class="page-heading">
      <div>
        <h1>学习工作台</h1>
        <p class="muted">欢迎，{{ dashboard?.user.displayName || userStore.user?.displayName || '学员' }}。</p>
      </div>
      <div class="heading-actions">
        <el-button @click="goMyLearning">我的学习</el-button>
        <el-button v-if="userStore.hasPermission('quiz:take')" type="primary" plain @click="goQuizCenter">测验中心</el-button>
      </div>
    </div>

    <p class="page-status" role="status" aria-live="polite">{{ statusText }}</p>
    <el-alert
      v-if="errorMessage"
      type="error"
      :closable="false"
      show-icon
      title="学习工作台加载失败"
      :description="errorMessage"
    >
      <el-button type="primary" plain :loading="loading" @click="loadDashboard">重新加载</el-button>
    </el-alert>

    <template v-if="dashboard">
      <section class="summary-grid" aria-label="学习数量摘要">
        <el-card><strong>{{ dashboard.summary.learningCourseCount }}</strong><span>学习中课程</span></el-card>
        <el-card><strong>{{ dashboard.summary.completedCourseCount }}</strong><span>已完成课程</span></el-card>
        <el-card><strong>{{ dashboard.summary.completedVideoCount }}</strong><span>已完成视频</span></el-card>
      </section>

      <el-card v-if="dashboard.continueLearning" class="continue-card">
        <template #header>继续学习</template>
        <h2>{{ dashboard.continueLearning.courseTitle }}</h2>
        <p class="muted">下一个视频：{{ dashboard.continueLearning.videoTitle }}</p>
        <el-button type="primary" @click="continueLearning(dashboard.continueLearning.courseId)">
          {{ dashboard.continueLearning.action === 'REVIEW' ? '复习课程' : '继续学习' }}
        </el-button>
      </el-card>
      <el-card v-else class="continue-card empty">
        <h2>还没有学习记录</h2>
        <p class="muted">前往课程中心选择一门课程开始学习。</p>
        <el-button type="primary" @click="goCenter">前往课程中心</el-button>
      </el-card>

      <el-card v-if="dashboard.recentCourses.length">
        <template #header>最近学习</template>
        <div class="recent-list">
          <LearningCourseCard
            v-for="item in dashboard.recentCourses"
            :key="item.courseId"
            :item="item"
            @action="continueLearning"
            @detail="openDetail"
          />
        </div>
      </el-card>
    </template>
  </main>
</template>

<style scoped>
.page-stack {
  display: grid;
  gap: 18px;
  max-width: 1200px;
  margin: 0 auto;
  padding: 24px 18px;
}

.page-heading {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 16px;
}

.page-heading h1 {
  font-size: 24px;
}

.heading-actions {
  display: flex;
  flex-wrap: wrap;
  gap: 10px;
}

.page-heading h1,
.continue-card h2 {
  margin: 0;
}

.muted,
.page-status {
  margin: 6px 0 0;
  color: #6b7280;
  font-size: 14px;
}

.page-status {
  min-height: 22px;
}

.summary-grid {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: 14px;
}

.summary-grid :deep(.el-card) {
  border-top: 3px solid #2563eb;
  transition: box-shadow 0.2s ease;
}

.summary-grid :deep(.el-card:hover) {
  box-shadow: 0 8px 20px rgb(15 23 42 / 10%);
}

.summary-grid :deep(.el-card__body) {
  display: grid;
  gap: 6px;
  text-align: center;
}

.summary-grid strong {
  font-size: 28px;
  color: #1d4ed8;
}

.summary-grid span {
  color: #6b7280;
  font-size: 13px;
}

.continue-card {
  min-width: 0;
  border-left: 4px solid #2563eb;
}

.recent-list {
  display: grid;
  gap: 12px;
}

@media (max-width: 720px) {
  .summary-grid {
    grid-template-columns: 1fr;
  }
}
</style>
