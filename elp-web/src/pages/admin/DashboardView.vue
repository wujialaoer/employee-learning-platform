<script setup lang="ts">
import { onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'

import { getAdminDashboard } from '@/api/admin/dashboard'
import type { AdminAuditRecord, AdminDashboardData } from '@/api/admin/dashboard'
import { loginLocation } from '@/api/auth/redirect'
import { isSessionLost } from '@/api/auth/auth'
import { useUserStore } from '@/stores/user'

const router = useRouter()
const userStore = useUserStore()
const dashboard = ref<AdminDashboardData | null>(null)
const loading = ref(false)
const errorMessage = ref('')
const statusText = ref('正在加载平台工作台……')

const actionLabels: Record<AdminAuditRecord['action'], string> = {
  SUBMIT: '提交审核',
  APPROVE: '审核通过',
  REJECT: '审核驳回',
  OFFLINE: '下架',
  REPUBLISH: '重新上架',
  EDIT: '下架编辑',
}
const statusLabels: Record<string, string> = {
  DRAFT: '草稿',
  PENDING_REVIEW: '待审核',
  PUBLISHED: '已发布',
  REJECTED: '已驳回',
  OFFLINE: '已下架',
}

async function loadDashboard(): Promise<void> {
  if (loading.value) return
  loading.value = true
  errorMessage.value = ''
  statusText.value = '正在加载平台工作台……'
  try {
    dashboard.value = await getAdminDashboard()
    statusText.value = '平台工作台数据已更新。'
  } catch (error) {
    if (isSessionLost(error)) {
      userStore.clearSession()
      await router.replace(loginLocation('/admin/dashboard'))
      return
    }
    errorMessage.value = error instanceof Error ? error.message : '工作台加载失败'
    statusText.value = '工作台加载失败，请重试。'
  } finally {
    loading.value = false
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
  void loadDashboard()
})
</script>

<template>
  <main class="page-stack">
    <div class="page-heading">
      <div>
        <h1>平台工作台</h1>
        <p class="muted">课程审核、学习概况与近期管理记录。</p>
      </div>
      <nav class="nav-links" aria-label="平台管理入口">
        <el-button v-if="userStore.hasPermission('user:manage')" @click="router.push('/admin/users')">用户管理</el-button>
        <el-button :loading="loading" @click="loadDashboard">刷新</el-button>
      </nav>
    </div>

    <p class="status" role="status" aria-live="polite">{{ statusText }}</p>
    <el-alert
      v-if="errorMessage"
      type="error"
      :closable="false"
      show-icon
      title="工作台加载失败"
      :description="errorMessage"
    />
    <div v-if="loading" class="state">正在加载平台工作台……</div>

    <template v-else-if="dashboard">
      <section class="metric-grid" aria-label="平台概况">
        <el-card>
          <span class="metric-label">待审核课程</span>
          <strong class="metric-value">{{ dashboard.summary.pendingReviewCount }}</strong>
          <el-button link type="primary" @click="router.push('/admin/course-audits')">去审核</el-button>
        </el-card>
        <el-card>
          <span class="metric-label">课程总数</span>
          <strong class="metric-value">{{ dashboard.summary.courseCount }}</strong>
        </el-card>
        <el-card>
          <span class="metric-label">已发布课程</span>
          <strong class="metric-value">{{ dashboard.summary.publishedCourseCount }}</strong>
        </el-card>
        <el-card>
          <span class="metric-label">学习人数</span>
          <strong class="metric-value">{{ dashboard.summary.learnerCount }}</strong>
        </el-card>
        <el-card>
          <span class="metric-label">待处理评价</span>
          <strong class="metric-value">{{ dashboard.summary.pendingModerationCount }}</strong>
          <el-button link type="primary" @click="router.push('/admin/reviews')">评价管理</el-button>
        </el-card>
      </section>

      <el-card>
        <template #header>课程学习状态分布</template>
        <div class="distribution" aria-label="课程学习状态数量">
          <span>未开始 <strong>{{ dashboard.learningStatusDistribution.notStartedCount }}</strong></span>
          <span>学习中 <strong>{{ dashboard.learningStatusDistribution.inProgressCount }}</strong></span>
          <span>已完成 <strong>{{ dashboard.learningStatusDistribution.completedCount }}</strong></span>
        </div>
        <p class="muted">这里统计课程学员关系数量，不是课程完成百分比。</p>
      </el-card>

      <el-card>
        <template #header>最近审核记录</template>
        <el-empty v-if="dashboard.recentAuditRecords.length === 0" description="暂无审核记录" />
        <el-table v-else :data="dashboard.recentAuditRecords" stripe>
          <el-table-column prop="courseTitle" label="课程" min-width="180" />
          <el-table-column label="动作" width="110">
            <template #default="{ row }">{{ actionLabels[row.action] }}</template>
          </el-table-column>
          <el-table-column label="操作人" min-width="120">
            <template #default="{ row }">{{ row.operator.displayName }}</template>
          </el-table-column>
          <el-table-column label="状态变化" min-width="170">
            <template #default="{ row }">
              {{ statusLabels[row.fromStatus] ?? '—' }} → {{ statusLabels[row.toStatus] }}
            </template>
          </el-table-column>
          <el-table-column label="时间" min-width="170">
            <template #default="{ row }">{{ formatTime(row.createdAt) }}</template>
          </el-table-column>
          <el-table-column label="操作" width="110" fixed="right">
            <template #default="{ row }">
              <el-button link type="primary" @click="router.push(`/admin/courses/${row.courseId}/audit`)">
                查看详情
              </el-button>
            </template>
          </el-table-column>
        </el-table>
      </el-card>
    </template>
  </main>
</template>

<style scoped>
.page-stack {
  display: grid;
  gap: 18px;
  max-width: 1280px;
  margin: 0 auto;
  padding: 24px 18px;
}
.page-heading {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 16px;
}
.nav-links {
  display: flex;
  flex-wrap: wrap;
  gap: 12px;
}
.page-heading h1 {
  margin: 0;
}
.muted,
.status {
  margin: 0;
  color: #6b7280;
  font-size: 13px;
}
.state {
  padding: 28px;
  border: 1px dashed #d1d5db;
  border-radius: 8px;
  text-align: center;
}
.metric-grid {
  display: grid;
  grid-template-columns: repeat(5, minmax(0, 1fr));
  gap: 12px;
}
.metric-grid :deep(.el-card__body) {
  display: grid;
  gap: 8px;
}
.metric-label {
  color: #6b7280;
  font-size: 13px;
}
.metric-value {
  font-size: 28px;
}
.metric-grid :deep(.el-button) {
  justify-self: start;
  margin-left: 0;
}
.distribution {
  display: flex;
  flex-wrap: wrap;
  gap: 24px;
  margin-bottom: 12px;
}
.distribution strong {
  margin-left: 8px;
  font-size: 20px;
}
@media (max-width: 1000px) {
  .metric-grid {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }
}
</style>
