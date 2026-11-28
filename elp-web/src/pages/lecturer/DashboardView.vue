<script setup lang="ts">
import { onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'

import { loginLocation } from '@/api/auth/redirect'
import { isSessionLost } from '@/api/auth/auth'
import { getLecturerDashboard } from '@/api/management/dashboard'
import { describeManagementError } from '@/api/management/courses'
import type { LecturerDashboardData } from '@/api/management/types'
import CourseList from '@/components/course/CourseList.vue'
import PermissionGate from '@/components/common/PermissionGate.vue'
import { PERMISSIONS } from '@/router/modules/permissions'
import { useUserStore } from '@/stores/user'

const router = useRouter()
const userStore = useUserStore()
const dashboard = ref<LecturerDashboardData | null>(null)
const loading = ref(false)
const errorMessage = ref('')
const statusText = ref('正在加载教学工作台……')

async function loadDashboard(): Promise<void> {
  if (loading.value) return
  loading.value = true
  errorMessage.value = ''
  statusText.value = '正在加载教学工作台……'
  try {
    dashboard.value = await getLecturerDashboard()
    statusText.value = '教学工作台已加载。'
  } catch (error) {
    if (isSessionLost(error)) {
      userStore.clearSession()
      await router.replace(loginLocation('/lecturer/dashboard'))
      return
    }
    errorMessage.value = describeManagementError(error).message
    statusText.value = '教学工作台加载失败，请重试。'
  } finally {
    loading.value = false
  }
}

function goCreate(): void {
  void router.push('/lecturer/courses/new')
}

function goEdit(courseId: string): void {
  void router.push(`/lecturer/courses/${courseId}/edit`)
}

function goPreview(courseId: string): void {
  void router.push(`/lecturer/courses/${courseId}/preview`)
}

function goQuizCenter(): void {
  void router.push('/quizzes')
}

onMounted(() => {
  void loadDashboard()
})
</script>

<template>
  <main class="page-stack lecturer-dashboard">
    <div class="page-heading">
      <div>
        <h1>教学工作台</h1>
        <p class="muted">仅统计当前讲师本人课程与待回复评价。</p>
      </div>
      <div class="heading-actions">
        <PermissionGate :permission="PERMISSIONS.courseCreate">
          <el-button type="primary" @click="goCreate">创建课程</el-button>
        </PermissionGate>
        <PermissionGate :permission="PERMISSIONS.quizTake">
          <el-button type="primary" plain @click="goQuizCenter">测验中心</el-button>
        </PermissionGate>
      </div>
    </div>

    <p class="page-status" role="status" aria-live="polite">{{ statusText }}</p>
    <el-alert
      v-if="errorMessage"
      type="error"
      :closable="false"
      show-icon
      title="教学工作台加载失败"
      :description="errorMessage"
    >
      <el-button type="primary" plain :loading="loading" @click="loadDashboard">重新加载</el-button>
    </el-alert>

    <section v-if="dashboard" class="summary-grid" aria-label="课程统计">
      <el-card><strong>{{ dashboard.summary.courseCount }}</strong><span>课程总数</span></el-card>
      <el-card><strong>{{ dashboard.summary.draftCount }}</strong><span>草稿</span></el-card>
      <el-card><strong>{{ dashboard.summary.pendingReviewCount }}</strong><span>待审核</span></el-card>
      <el-card><strong>{{ dashboard.summary.publishedCount }}</strong><span>已发布</span></el-card>
      <el-card><strong>{{ dashboard.summary.rejectedCount }}</strong><span>已驳回</span></el-card>
      <el-card><strong>{{ dashboard.summary.pendingReplyCount }}</strong><span>待回复评价</span></el-card>
    </section>

    <el-card v-if="dashboard" class="recent-card">
      <template #header>
        <div class="section-heading">
          <h2>最近课程</h2>
          <PermissionGate :permission="PERMISSIONS.courseCreate">
            <el-button type="primary" link @click="goCreate">创建课程</el-button>
          </PermissionGate>
        </div>
      </template>
      <CourseList
        :items="dashboard.recentCourses"
        :loading="loading"
        :can-create="userStore.hasPermission(PERMISSIONS.courseCreate)"
        empty-text="还没有课程，点击创建开始。"
        @create="goCreate"
        @edit="goEdit"
        @preview="goPreview"
      />
    </el-card>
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

.page-heading,
.section-heading {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 16px;
}

.heading-actions {
  display: flex;
  flex-wrap: wrap;
  gap: 10px;
}

.page-heading h1,
.section-heading h2 {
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
  grid-template-columns: repeat(6, minmax(0, 1fr));
  gap: 12px;
}

.summary-grid :deep(.el-card__body) {
  display: grid;
  gap: 6px;
  text-align: center;
}

.summary-grid strong {
  font-size: 24px;
}

.summary-grid span {
  color: #6b7280;
  font-size: 13px;
}

.recent-card {
  min-width: 0;
}

@media (max-width: 900px) {
  .summary-grid {
    grid-template-columns: repeat(3, minmax(0, 1fr));
  }
}
</style>
