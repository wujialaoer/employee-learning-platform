<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'

import { getAdminDashboard } from '@/api/admin/dashboard'
import type { AdminDashboardData } from '@/api/admin/dashboard'
import { useSessionGuard } from '@/composables/useSessionGuard'
import { AUDIT_ACTION_LABELS, COURSE_STATUS_LABELS } from '@/constants/course'
import { PERMISSIONS } from '@/router/modules/permissions'
import { useUserStore } from '@/stores/user'
import { formatDateTime } from '@/utils/format'

const router = useRouter()
const userStore = useUserStore()
const { handleSessionLost } = useSessionGuard()
const dashboard = ref<AdminDashboardData | null>(null)
const loading = ref(false)
const errorMessage = ref('')
const statusText = ref('正在加载平台工作台……')
const displayName = computed(
  () => userStore.user?.displayName || userStore.user?.username || '管理员',
)

const actionLabels = AUDIT_ACTION_LABELS
const statusLabels: Record<string, string> = COURSE_STATUS_LABELS
/** 状态分布条的展示行：宽度为相对最大值的数量占比，不是课程完成百分比。 */
const distributionRows = computed(() => {
  const distribution = dashboard.value?.learningStatusDistribution
  if (!distribution) return []
  const rows = [
    { key: 'notStarted', label: '未开始', count: distribution.notStartedCount, tone: 's1' },
    { key: 'inProgress', label: '学习中', count: distribution.inProgressCount, tone: '' },
    { key: 'completed', label: '已完成', count: distribution.completedCount, tone: 's3' },
  ]
  const max = Math.max(...rows.map((row) => row.count), 1)
  return rows.map((row) => ({ ...row, width: `${Math.round((row.count / max) * 1000) / 10}%` }))
})

async function loadDashboard(): Promise<void> {
  if (loading.value) return
  loading.value = true
  errorMessage.value = ''
  statusText.value = '正在加载平台工作台……'
  try {
    dashboard.value = await getAdminDashboard()
    statusText.value = '平台工作台数据已更新。'
  } catch (error) {
    if (await handleSessionLost(error, '/admin/dashboard')) return
    errorMessage.value = error instanceof Error ? error.message : '工作台加载失败'
    statusText.value = '工作台加载失败，请重试。'
  } finally {
    loading.value = false
  }
}

const formatTime = formatDateTime

onMounted(() => {
  void loadDashboard()
})
</script>

<template>
  <main class="admin-dashboard">
    <header class="page-heading">
      <div class="page-heading-copy">
        <h1>平台工作台</h1>
        <p class="muted">{{ displayName }}，你好。课程审核、学习概况与近期管理记录如下。</p>
      </div>
      <div class="page-actions">
        <el-button :loading="loading" @click="loadDashboard">刷新</el-button>
      </div>
    </header>

    <p class="sr-only" role="status" aria-live="polite">{{ statusText }}</p>
    <el-alert
      v-if="errorMessage"
      class="page-alert"
      type="error"
      :closable="false"
      show-icon
      title="工作台加载失败"
      :description="errorMessage"
    >
      <el-button type="primary" plain :loading="loading" @click="loadDashboard">重新加载</el-button>
    </el-alert>

    <el-skeleton v-if="loading && !dashboard" class="page-skeleton" :rows="8" animated />

    <template v-else-if="dashboard">
      <section class="ui-metrics" aria-label="平台概况">
        <article class="ui-metric">
          <div class="ui-lb">待审核课程</div>
          <div class="ui-vl">{{ dashboard.summary.pendingReviewCount }}</div>
          <el-button
            v-if="userStore.hasPermission(PERMISSIONS.courseAudit)"
            link
            type="primary"
            class="metric-link"
            @click="router.push('/admin/course-audits')"
          >
            去审核
          </el-button>
        </article>
        <article class="ui-metric">
          <div class="ui-lb">课程总数</div>
          <div class="ui-vl">{{ dashboard.summary.courseCount }}</div>
          <div class="ui-sb">平台全部课程</div>
        </article>
        <article class="ui-metric">
          <div class="ui-lb">已发布课程</div>
          <div class="ui-vl">{{ dashboard.summary.publishedCourseCount }}</div>
          <div class="ui-sb">学员端当前可见</div>
        </article>
        <article class="ui-metric">
          <div class="ui-lb">学习人数</div>
          <div class="ui-vl">{{ dashboard.summary.learnerCount }}</div>
          <div class="ui-sb">已有学习记录</div>
        </article>
        <article class="ui-metric">
          <div class="ui-lb">待处理评论</div>
          <div class="ui-vl">{{ dashboard.summary.pendingModerationCount }}</div>
        </article>
      </section>

      <section class="ui-card distribution-card" aria-labelledby="distribution-title">
        <div class="ui-card-h">
          <h2 id="distribution-title">课程学习状态分布</h2>
          <span class="ui-meta">按学员与课程的关系统计数量。</span>
        </div>
        <div class="ui-card-b">
          <div class="dist" aria-label="课程学习状态数量">
            <div v-for="row in distributionRows" :key="row.key" class="dist-row" :class="row.tone">
              <span>{{ row.label }}</span>
              <div class="dist-track" aria-hidden="true"><i :style="{ width: row.width }"></i></div>
              <strong>{{ row.count }}</strong>
            </div>
          </div>
          <p class="ui-note distribution-note">这里统计课程学员关系数量，不是课程完成百分比。</p>
        </div>
      </section>

      <div class="ui-cols">
        <div class="ui-stack">
          <section class="ui-card" aria-labelledby="recent-audits-title">
            <div class="ui-card-h">
              <div class="ui-card-title">
                <h2 id="recent-audits-title">最近审核记录</h2>
                <span class="ui-meta">展示最近发生的课程审核与状态变更。</span>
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
            <div v-if="dashboard.recentAuditRecords.length === 0" class="ui-empty table-empty">
              <strong class="ui-empty-title">暂无审核记录</strong>
              <p class="ui-empty-desc">课程审核或状态变更后，记录会显示在这里。</p>
            </div>
            <div v-else class="table-scroll">
              <el-table :data="dashboard.recentAuditRecords" stripe>
                <el-table-column prop="courseTitle" label="课程" min-width="180" />
                <el-table-column label="讲师" min-width="100">
                  <template #default="{ row }">{{ row.lecturer?.displayName || '—' }}</template>
                </el-table-column>
                <el-table-column label="动作" width="100">
                  <template #default="{ row }">{{ actionLabels[row.action] }}</template>
                </el-table-column>
                <el-table-column label="状态变化" min-width="160">
                  <template #default="{ row }">
                    {{ statusLabels[row.fromStatus] ?? '—' }} → {{ statusLabels[row.toStatus] }}
                  </template>
                </el-table-column>
                <el-table-column label="版本" width="80">
                  <template #default="{ row }">{{ row.courseVersion !== undefined ? `v${row.courseVersion}` : '—' }}</template>
                </el-table-column>
                <el-table-column label="时间" min-width="160">
                  <template #default="{ row }">{{ formatTime(row.createdAt) }}</template>
                </el-table-column>
                <el-table-column label="操作" width="90" fixed="right">
                  <template #default="{ row }">
                    <el-button link type="primary" @click="router.push(`/admin/courses/${row.courseId}/audit`)">
                      详情
                    </el-button>
                  </template>
                </el-table-column>
              </el-table>
            </div>
          </section>
        </div>

        <div class="ui-stack">
          <section class="ui-card" aria-labelledby="shortcut-title">
            <div class="ui-card-h">
              <h2 id="shortcut-title">快捷入口</h2>
              <span class="ui-meta">前往当前账号有权限的管理模块。</span>
            </div>
            <button
              v-if="userStore.hasPermission(PERMISSIONS.courseAudit)"
              type="button"
              class="ui-lrow shortcut-item"
              @click="router.push('/admin/course-audits')"
            >
              <span class="ui-ic" aria-hidden="true">审</span>
              <span class="shortcut-copy">
                <strong>课程审核</strong>
                <small>处理待审核与审核历史</small>
              </span>
              <span class="ui-sp"></span>
              <span class="ui-link shortcut-arrow" aria-hidden="true">→</span>
            </button>
            <button
              v-if="userStore.hasPermission(PERMISSIONS.courseManageAll)"
              type="button"
              class="ui-lrow shortcut-item"
              @click="router.push('/admin/courses')"
            >
              <span class="ui-ic" aria-hidden="true">课</span>
              <span class="shortcut-copy">
                <strong>全部课程</strong>
                <small>预览、编辑与下架课程</small>
              </span>
              <span class="ui-sp"></span>
              <span class="ui-link shortcut-arrow" aria-hidden="true">→</span>
            </button>
            <button
              v-if="userStore.hasPermission(PERMISSIONS.categoryManage)"
              type="button"
              class="ui-lrow shortcut-item"
              @click="router.push('/admin/categories')"
            >
              <span class="ui-ic" aria-hidden="true">类</span>
              <span class="shortcut-copy">
                <strong>分类管理</strong>
                <small>维护分类名称与启停状态</small>
              </span>
              <span class="ui-sp"></span>
              <span class="ui-link shortcut-arrow" aria-hidden="true">→</span>
            </button>
            <button
              v-if="userStore.hasPermission(PERMISSIONS.reviewModerate)"
              type="button"
              class="ui-lrow shortcut-item"
              @click="router.push('/admin/comments')"
            >
              <span class="ui-ic" aria-hidden="true">评</span>
              <span class="shortcut-copy">
                <strong>评价管理</strong>
                <small>隐藏或恢复课程评价内容</small>
              </span>
              <span class="ui-sp"></span>
              <span class="ui-link shortcut-arrow" aria-hidden="true">→</span>
            </button>
            <button
              v-if="userStore.hasPermission(PERMISSIONS.statsAll)"
              type="button"
              class="ui-lrow shortcut-item"
              @click="router.push('/admin/statistics')"
            >
              <span class="ui-ic" aria-hidden="true">统</span>
              <span class="shortcut-copy">
                <strong>学习统计</strong>
                <small>查看全平台学习与评价数据</small>
              </span>
              <span class="ui-sp"></span>
              <span class="ui-link shortcut-arrow" aria-hidden="true">→</span>
            </button>
          </section>
        </div>
      </div>
    </template>
  </main>
</template>

<style scoped>
/* 设计稿 17-管理员工作台：页头 + 5 张指标卡 + 学习状态分布条 + 左“最近审核记录”表 / 右“快捷入口”行列表 */
.admin-dashboard {
  min-width: 0;
}

.page-heading {
  margin-bottom: 16px;
}

.page-alert,
.page-skeleton {
  margin-bottom: 16px;
}

/* 指标卡内的“去审核”链接：同设计稿 .metric .lk（12px，贴左） */
.metric-link {
  display: flex;
  justify-content: flex-start;
  margin-top: 4px;
  padding: 0;
  font-size: 12px;
  line-height: 1.5;
}

.distribution-card {
  margin-bottom: 16px;
}

/* 状态分布条：数量占比（相对最大值），不是完成百分比；轨道纯装饰，对读屏隐藏 */
.dist {
  display: grid;
  gap: 12px;
}

.dist-row {
  display: grid;
  grid-template-columns: 72px minmax(0, 1fr) 72px;
  align-items: center;
  gap: 12px;
  color: var(--elp-text-secondary);
  font-size: 13px;
}

.dist-row strong {
  text-align: right;
  color: var(--elp-text);
  font-weight: 600;
  font-variant-numeric: tabular-nums;
}

.dist-track {
  height: 8px;
  border-radius: 4px;
  background: var(--elp-hairline);
  overflow: hidden;
}

.dist-track i {
  display: block;
  height: 100%;
  border-radius: 4px;
  background: var(--elp-primary);
}

.dist-row.s1 .dist-track i {
  background: var(--elp-border-strong);
}

.dist-row.s3 .dist-track i {
  background: var(--elp-success);
}

.distribution-note {
  margin: 14px 0 0;
}

.table-scroll {
  width: 100%;
  min-width: 0;
  overflow-x: auto;
}

/* 快捷入口：整行是一个原生按钮，外观对齐设计稿 .lrow 列表行 */
.shortcut-item {
  width: 100%;
  border: 0;
  border-bottom: 1px solid var(--elp-hairline-row);
  background: transparent;
  color: var(--elp-text);
  font: inherit;
  text-align: left;
  cursor: pointer;
  transition: background-color 0.18s ease;
}

.shortcut-item:last-child {
  border-bottom: 0;
}

.shortcut-item:hover {
  background: var(--elp-primary-soft);
}

.shortcut-copy {
  display: grid;
  min-width: 0;
  gap: 4px;
}

.shortcut-copy strong {
  color: var(--elp-text);
  font-size: 14px;
  font-weight: 500;
  line-height: 1.25;
}

.shortcut-copy small {
  overflow: hidden;
  color: var(--elp-muted);
  font-size: 12px;
  line-height: 1.25;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.shortcut-arrow {
  flex: 0 0 auto;
}

@media (prefers-reduced-motion: reduce) {
  .shortcut-item {
    transition: none;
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
}
</style>
