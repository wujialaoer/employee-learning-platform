<script setup lang="ts">
import { onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'

import { getAdminDashboard } from '@/api/admin/dashboard'
import type { AdminAuditRecord, AdminDashboardData } from '@/api/admin/dashboard'
import { loginLocation } from '@/api/auth/redirect'
import { isSessionLost } from '@/api/auth/auth'
import { PERMISSIONS } from '@/router/modules/permissions'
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
  <main class="page-stack admin-dashboard">
    <header class="page-heading">
      <div class="page-heading-copy">
        <span class="page-eyebrow">平台管理 / 工作台</span>
        <h1>平台工作台</h1>
        <p class="muted">课程审核、学习概况与近期管理记录。</p>
      </div>
      <div class="page-actions">
        <el-button :loading="loading" @click="loadDashboard">刷新</el-button>
      </div>
    </header>

    <p class="page-status" role="status" aria-live="polite">{{ statusText }}</p>
    <el-alert
      v-if="errorMessage"
      type="error"
      :closable="false"
      show-icon
      title="工作台加载失败"
      :description="errorMessage"
    >
      <el-button type="primary" plain :loading="loading" @click="loadDashboard">重新加载</el-button>
    </el-alert>

    <el-skeleton v-if="loading && !dashboard" :rows="8" animated />

    <template v-else-if="dashboard">
      <section class="metric-grid" aria-label="平台概况">
        <article class="metric-card metric-card--accent">
          <div class="metric-top">
            <span class="metric-label">待审核课程</span>
            <span class="metric-mark" aria-hidden="true">审</span>
          </div>
          <strong class="metric-value">{{ dashboard.summary.pendingReviewCount }}</strong>
          <el-button
            v-if="userStore.hasPermission(PERMISSIONS.courseAudit)"
            link
            type="primary"
            @click="router.push('/admin/course-audits')"
          >
            去审核
          </el-button>
        </article>
        <article class="metric-card">
          <div class="metric-top">
            <span class="metric-label">课程总数</span>
            <span class="metric-mark" aria-hidden="true">课</span>
          </div>
          <strong class="metric-value">{{ dashboard.summary.courseCount }}</strong>
          <span class="metric-footnote">平台全部课程</span>
        </article>
        <article class="metric-card">
          <div class="metric-top">
            <span class="metric-label">已发布课程</span>
            <span class="metric-mark" aria-hidden="true">发</span>
          </div>
          <strong class="metric-value">{{ dashboard.summary.publishedCourseCount }}</strong>
          <span class="metric-footnote">学员端当前可见</span>
        </article>
        <article class="metric-card">
          <div class="metric-top">
            <span class="metric-label">学习人数</span>
            <span class="metric-mark" aria-hidden="true">学</span>
          </div>
          <strong class="metric-value">{{ dashboard.summary.learnerCount }}</strong>
          <span class="metric-footnote">已有学习记录</span>
        </article>
        <article class="metric-card">
          <div class="metric-top">
            <span class="metric-label">待处理评论</span>
            <span class="metric-mark" aria-hidden="true">评</span>
          </div>
          <strong class="metric-value">{{ dashboard.summary.pendingModerationCount }}</strong>
          <el-button
            v-if="userStore.hasPermission(PERMISSIONS.reviewModerate)"
            link
            type="primary"
            @click="router.push('/admin/comments')"
          >
            评论管理
          </el-button>
        </article>
      </section>

      <div class="dashboard-overview">
        <section class="surface-panel distribution-panel" aria-labelledby="distribution-title">
          <div class="panel-heading">
            <div>
              <h2 id="distribution-title">课程学习状态分布</h2>
              <p>按学员与课程的关系统计数量。</p>
            </div>
          </div>
          <div class="distribution" aria-label="课程学习状态数量">
            <div class="distribution-item">
              <span>未开始</span>
              <strong>{{ dashboard.learningStatusDistribution.notStartedCount }}</strong>
            </div>
            <div class="distribution-item">
              <span>学习中</span>
              <strong>{{ dashboard.learningStatusDistribution.inProgressCount }}</strong>
            </div>
            <div class="distribution-item">
              <span>已完成</span>
              <strong>{{ dashboard.learningStatusDistribution.completedCount }}</strong>
            </div>
          </div>
          <p class="panel-note">这里统计课程学员关系数量，不是课程完成百分比。</p>
        </section>

        <section class="surface-panel shortcut-panel" aria-labelledby="shortcut-title">
          <div class="panel-heading">
            <div>
              <h2 id="shortcut-title">快捷入口</h2>
              <p>前往当前账号有权限的管理模块。</p>
            </div>
          </div>
          <div class="shortcut-grid">
            <button
              v-if="userStore.hasPermission(PERMISSIONS.courseAudit)"
              type="button"
              class="shortcut-item"
              @click="router.push('/admin/course-audits')"
            >
              <span class="shortcut-copy">
                <strong>课程审核</strong>
                <small>处理待审核与审核历史</small>
              </span>
              <span class="shortcut-arrow" aria-hidden="true">→</span>
            </button>
            <button
              v-if="userStore.hasPermission(PERMISSIONS.courseManageAll)"
              type="button"
              class="shortcut-item"
              @click="router.push('/admin/courses')"
            >
              <span class="shortcut-copy">
                <strong>全部课程</strong>
                <small>预览、编辑与下架课程</small>
              </span>
              <span class="shortcut-arrow" aria-hidden="true">→</span>
            </button>
            <button
              v-if="userStore.hasPermission(PERMISSIONS.categoryManage)"
              type="button"
              class="shortcut-item"
              @click="router.push('/admin/categories')"
            >
              <span class="shortcut-copy">
                <strong>分类管理</strong>
                <small>维护分类名称与启停状态</small>
              </span>
              <span class="shortcut-arrow" aria-hidden="true">→</span>
            </button>
            <button
              v-if="userStore.hasPermission(PERMISSIONS.reviewModerate)"
              type="button"
              class="shortcut-item"
              @click="router.push('/admin/comments')"
            >
              <span class="shortcut-copy">
                <strong>评论处置</strong>
                <small>隐藏或恢复公开评论</small>
              </span>
              <span class="shortcut-arrow" aria-hidden="true">→</span>
            </button>
          </div>
        </section>
      </div>

      <section class="table-panel recent-audits" aria-labelledby="recent-audits-title">
        <div class="table-toolbar recent-toolbar">
          <div class="panel-heading">
            <div>
              <h2 id="recent-audits-title">最近审核记录</h2>
              <p>展示最近发生的课程审核与状态变更。</p>
            </div>
          </div>
          <el-button
            v-if="userStore.hasPermission(PERMISSIONS.courseAudit)"
            link
            type="primary"
            @click="router.push('/admin/course-audits')"
          >
            查看全部
          </el-button>
        </div>
        <div v-if="dashboard.recentAuditRecords.length === 0" class="page-empty recent-empty">
          <strong>暂无审核记录</strong>
          <p>课程审核或状态变更后，记录会显示在这里。</p>
        </div>
        <div v-else class="table-scroll">
          <el-table :data="dashboard.recentAuditRecords" stripe>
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
        </div>
      </section>
    </template>
  </main>
</template>

<style scoped>
.page-eyebrow {
  display: block;
  margin-bottom: 7px;
  color: var(--elp-primary);
  font-size: 12px;
  font-weight: 700;
  letter-spacing: 2px;
}

.page-status {
  min-height: 20px;
  margin: 0;
  color: var(--elp-muted);
  font-size: 13px;
}

.metric-grid {
  display: grid;
  grid-template-columns: repeat(5, minmax(0, 1fr));
  gap: 14px;
}

.metric-card {
  display: grid;
  min-width: 0;
  gap: 14px;
  padding: 20px;
  border: 1px solid var(--elp-border);
  border-radius: var(--elp-radius);
  background: var(--elp-surface);
  box-shadow: var(--elp-shadow-soft);
}

.metric-card--accent {
  border-color: var(--elp-primary);
  background: var(--elp-primary-soft);
}

.metric-top {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
}

.metric-label {
  color: var(--elp-muted);
  font-size: 13px;
  font-weight: 600;
}

.metric-mark {
  display: grid;
  flex: 0 0 auto;
  width: 30px;
  height: 30px;
  place-items: center;
  border-radius: 9px;
  background: var(--elp-primary-soft);
  color: var(--elp-primary-dark);
  font-size: 12px;
  font-weight: 700;
}

.metric-card--accent .metric-mark {
  background: var(--elp-primary);
  color: var(--elp-surface);
}

.metric-value {
  color: var(--elp-navy);
  font-size: 32px;
  line-height: 1;
}

.metric-footnote {
  color: var(--elp-muted);
  font-size: 12px;
}

.metric-card :deep(.el-button) {
  justify-self: start;
  min-height: auto;
  margin-left: 0;
  padding-left: 0;
}

.dashboard-overview {
  display: grid;
  grid-template-columns: minmax(0, 1.25fr) minmax(320px, 0.75fr);
  gap: 18px;
}

.distribution-panel,
.shortcut-panel {
  min-width: 0;
  padding: 22px;
}

.distribution {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: 12px;
}

.distribution-item {
  display: grid;
  gap: 8px;
  padding: 16px;
  border: 1px solid var(--elp-border);
  border-radius: 12px;
  background: var(--elp-surface-soft);
}

.distribution-item span {
  color: var(--elp-muted);
  font-size: 13px;
}

.distribution-item strong {
  color: var(--elp-navy);
  font-size: 24px;
  line-height: 1.2;
}

.panel-note {
  margin: 16px 0 0;
  color: var(--elp-muted);
  font-size: 12px;
  line-height: 1.7;
}

.shortcut-grid {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 10px;
}

.shortcut-item {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  width: 100%;
  min-width: 0;
  padding: 14px;
  border: 1px solid var(--elp-border);
  border-radius: 12px;
  background: var(--elp-surface);
  color: var(--elp-text);
  text-align: left;
  cursor: pointer;
  transition: border-color 0.18s ease, background-color 0.18s ease;
}

.shortcut-item:hover {
  border-color: var(--elp-primary);
  background: var(--elp-primary-soft);
}

.shortcut-copy {
  display: grid;
  min-width: 0;
  gap: 4px;
}

.shortcut-copy strong {
  color: var(--elp-navy);
  font-size: 14px;
}

.shortcut-copy small {
  overflow: hidden;
  color: var(--elp-muted);
  font-size: 11px;
  line-height: 1.5;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.shortcut-arrow {
  flex: 0 0 auto;
  color: var(--elp-primary);
  font-size: 18px;
}

.recent-toolbar .panel-heading {
  margin-bottom: 0;
}

.recent-empty {
  border: 0;
  border-radius: 0;
  box-shadow: none;
}

.table-scroll {
  width: 100%;
  min-width: 0;
  overflow-x: auto;
}

.table-pagination :deep(.el-pagination) {
  flex-wrap: wrap;
  justify-content: flex-end;
  gap: 8px 4px;
}

@media (max-width: 1240px) {
  .metric-grid {
    grid-template-columns: repeat(3, minmax(0, 1fr));
  }

  .dashboard-overview {
    grid-template-columns: 1fr;
  }
}

@media (max-width: 760px) {
  .page-heading {
    align-items: flex-start;
    flex-direction: column;
  }

  .page-actions {
    width: 100%;
  }

  .metric-grid {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }
}

@media (max-width: 520px) {
  .metric-grid,
  .distribution,
  .shortcut-grid {
    grid-template-columns: 1fr;
  }

  .distribution-panel,
  .shortcut-panel {
    padding: 18px;
  }
}
</style>
