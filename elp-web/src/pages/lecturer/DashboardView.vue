<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'

import { loginLocation } from '@/api/auth/redirect'
import { isSessionLost } from '@/api/auth/auth'
import { getLecturerDashboard } from '@/api/management/dashboard'
import { describeManagementError } from '@/api/management/courses'
import type { CourseStatus, LecturerDashboardData } from '@/api/management/types'
import CourseCoverImage from '@/components/course/CourseCoverImage.vue'
import PermissionGate from '@/components/common/PermissionGate.vue'
import MetricCard from '@/components/statistics/MetricCard.vue'
import { PERMISSIONS } from '@/router/modules/permissions'
import { useUserStore } from '@/stores/user'

const router = useRouter()
const userStore = useUserStore()
const dashboard = ref<LecturerDashboardData | null>(null)
const loading = ref(false)
const errorMessage = ref('')
const statusText = ref('正在加载教学工作台……')

const statusLabels: Record<CourseStatus, string> = {
  DRAFT: '草稿',
  PENDING_REVIEW: '待审核',
  PUBLISHED: '已发布',
  REJECTED: '已驳回',
  OFFLINE: '已下架',
}
const statusTypes: Record<CourseStatus, 'info' | 'warning' | 'success' | 'danger'> = {
  DRAFT: 'info',
  PENDING_REVIEW: 'warning',
  PUBLISHED: 'success',
  REJECTED: 'danger',
  OFFLINE: 'info',
}
const pendingTaskCount = computed(() => {
  const summary = dashboard.value?.summary
  if (!summary) return 0
  return summary.draftCount + summary.pendingReviewCount + summary.rejectedCount + summary.pendingReplyCount
})
const rejectedCourses = computed(
  () => dashboard.value?.recentCourses.filter((course) => course.status === 'REJECTED') ?? [],
)

function formatDateTime(value: string | null): string {
  if (!value) return '—'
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

function goCourses(): void {
  void router.push('/lecturer/courses')
}

function goComments(): void {
  void router.push('/lecturer/comments')
}

function goStatistics(): void {
  void router.push('/lecturer/statistics')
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
    <header class="page-heading">
      <div class="page-heading-copy">
        <span class="page-eyebrow">讲师工作台</span>
        <h1>教学工作台</h1>
        <p class="muted">管理本人课程、审核进度与学员评论，集中处理教学事务。</p>
      </div>
      <div class="page-actions">
        <PermissionGate :permission="PERMISSIONS.courseCreate">
          <el-button type="primary" @click="goCreate">创建课程</el-button>
        </PermissionGate>
        <PermissionGate :permission="PERMISSIONS.courseReplyOwn">
          <el-button plain @click="goComments">回复评论</el-button>
        </PermissionGate>
      </div>
    </header>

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

    <div v-if="loading && !dashboard" class="dashboard-loading" aria-hidden="true">
      <div class="metric-grid">
        <span v-for="placeholder in 6" :key="placeholder" class="metric-placeholder"></span>
      </div>
      <div class="panel-placeholder table-placeholder"></div>
      <div class="dashboard-bottom">
        <div v-for="placeholder in 3" :key="placeholder" class="panel-placeholder"></div>
      </div>
    </div>

    <template v-else-if="dashboard">
      <section class="metric-grid dashboard-metrics" aria-label="课程统计">
        <MetricCard label="课程总数" :value="dashboard.summary.courseCount" hint="本人课程" />
        <MetricCard label="草稿" :value="dashboard.summary.draftCount" hint="待继续完善" />
        <MetricCard label="待审核" :value="dashboard.summary.pendingReviewCount" hint="审核进行中" />
        <MetricCard label="已发布" :value="dashboard.summary.publishedCount" hint="学员可见" />
        <MetricCard label="已驳回" :value="dashboard.summary.rejectedCount" hint="需要修改" />
        <MetricCard label="待回复评论" :value="dashboard.summary.pendingReplyCount" hint="等待讲师处理" />
      </section>

      <section class="table-panel recent-panel" aria-labelledby="recent-title">
        <div class="table-toolbar recent-toolbar">
          <div class="panel-heading">
            <div>
              <h2 id="recent-title">最近课程</h2>
              <p>查看最近维护的课程与当前状态。</p>
            </div>
          </div>
          <el-button link type="primary" @click="goCourses">查看全部</el-button>
        </div>

        <el-skeleton v-if="loading && !dashboard" :rows="6" animated aria-label="正在加载最近课程" />
        <div v-else-if="dashboard.recentCourses.length === 0" class="page-empty table-empty">
          <strong>暂无最近课程</strong>
          <p>创建课程后，可在这里继续编辑和维护内容。</p>
          <PermissionGate :permission="PERMISSIONS.courseCreate">
            <el-button type="primary" plain @click="goCreate">创建第一门课程</el-button>
          </PermissionGate>
        </div>
        <el-table v-else :data="dashboard.recentCourses" v-loading="loading" stripe>
          <el-table-column label="课程" min-width="320">
            <template #default="{ row }">
              <div class="course-cell">
                <CourseCoverImage :cover="row.cover" :alt="`${row.courseTitle} 封面`" />
                <div class="course-cell-copy">
                  <strong>{{ row.courseTitle }}</strong>
                  <span class="course-cell-meta">
                    有效视频 {{ row.validVideoCount }} · 已完成视频记录 {{ row.completedVideoRecordCount }}
                  </span>
                </div>
              </div>
            </template>
          </el-table-column>
          <el-table-column prop="category.name" label="分类" min-width="120" />
          <el-table-column label="状态" width="110">
            <template #default="{ row }">
              <el-tag :type="statusTypes[row.status]" size="small">{{ statusLabels[row.status] }}</el-tag>
            </template>
          </el-table-column>
          <el-table-column label="更新时间" min-width="170">
            <template #default="{ row }">{{ formatDateTime(row.updatedAt) }}</template>
          </el-table-column>
          <el-table-column label="操作" width="170" fixed="right">
            <template #default="{ row }">
              <el-button v-if="row.capabilities.canEdit" link type="primary" @click="goEdit(row.courseId)">编辑</el-button>
              <el-button v-if="row.capabilities.canPreview" link type="primary" @click="goPreview(row.courseId)">预览</el-button>
              <el-tag v-if="!row.capabilities.canEdit" type="info" size="small">只读</el-tag>
            </template>
          </el-table-column>
        </el-table>
      </section>

      <div class="dashboard-bottom">
        <section class="surface-panel todo-panel" aria-labelledby="todo-title">
          <div class="panel-heading">
            <div>
              <h2 id="todo-title">待办事项</h2>
              <p>优先处理需要讲师介入的事项。</p>
            </div>
            <span class="todo-total" aria-label="待办总数">{{ pendingTaskCount }}</span>
          </div>

          <div v-if="pendingTaskCount > 0" class="todo-list">
            <button
              v-if="dashboard.summary.pendingReplyCount > 0"
              type="button"
              class="todo-item"
              @click="goComments"
            >
              <span class="todo-copy">
                <strong>待回复评论</strong>
                <small>及时回应学员反馈</small>
              </span>
              <span class="todo-count">{{ dashboard.summary.pendingReplyCount }}</span>
            </button>
            <button
              v-if="dashboard.summary.rejectedCount > 0"
              type="button"
              class="todo-item"
              @click="goCourses"
            >
              <span class="todo-copy">
                <strong>已驳回课程</strong>
                <small>查看原因并修改</small>
              </span>
              <span class="todo-count">{{ dashboard.summary.rejectedCount }}</span>
            </button>
            <button
              v-if="dashboard.summary.draftCount > 0"
              type="button"
              class="todo-item"
              @click="goCourses"
            >
              <span class="todo-copy">
                <strong>草稿课程</strong>
                <small>继续完善课程内容</small>
              </span>
              <span class="todo-count">{{ dashboard.summary.draftCount }}</span>
            </button>
            <button
              v-if="dashboard.summary.pendingReviewCount > 0"
              type="button"
              class="todo-item"
              @click="goCourses"
            >
              <span class="todo-copy">
                <strong>待审核课程</strong>
                <small>跟踪课程审核状态</small>
              </span>
              <span class="todo-count">{{ dashboard.summary.pendingReviewCount }}</span>
            </button>
          </div>
          <div v-else class="page-empty compact-empty">
            <strong>暂无待办事项</strong>
            <p>当前课程与评论均已处理完成。</p>
          </div>
        </section>

        <section class="surface-panel feedback-panel" aria-labelledby="feedback-title">
          <div class="panel-heading">
            <div>
              <h2 id="feedback-title">审核反馈</h2>
              <p>仅展示最近课程中的驳回记录。</p>
            </div>
          </div>
          <div v-if="rejectedCourses.length > 0" class="feedback-list">
            <article v-for="course in rejectedCourses" :key="course.courseId" class="feedback-item">
              <div class="feedback-copy">
                <strong>{{ course.courseTitle }}</strong>
                <p>{{ course.rejectionReason || '课程已被驳回，请在编辑页查看审核信息。' }}</p>
              </div>
              <el-button v-if="course.capabilities.canEdit" size="small" plain @click="goEdit(course.courseId)">修改</el-button>
            </article>
          </div>
          <div v-else class="page-empty compact-empty">
            <strong>暂无审核反馈</strong>
            <p>最近课程没有需要处理的驳回记录。</p>
          </div>
        </section>

        <section class="surface-panel quick-panel" aria-labelledby="quick-title">
          <div class="panel-heading">
            <div>
              <h2 id="quick-title">快捷操作</h2>
              <p>进入常用教学管理功能。</p>
            </div>
          </div>
          <div class="quick-actions">
            <PermissionGate :permission="PERMISSIONS.courseCreate">
              <el-button class="quick-action" @click="goCreate">
                <span class="quick-copy"><strong>创建课程</strong><small>新增课程草稿</small></span>
              </el-button>
            </PermissionGate>
            <PermissionGate :permission="[PERMISSIONS.courseManageOwn, PERMISSIONS.courseManageAll]">
              <el-button class="quick-action" @click="goCourses">
                <span class="quick-copy"><strong>我的课程</strong><small>管理课程与章节</small></span>
              </el-button>
            </PermissionGate>
            <PermissionGate :permission="PERMISSIONS.courseReplyOwn">
              <el-button class="quick-action" @click="goComments">
                <span class="quick-copy"><strong>课程评论</strong><small>查看并回复评论</small></span>
              </el-button>
            </PermissionGate>
            <PermissionGate :permission="PERMISSIONS.statsOwnCourses">
              <el-button class="quick-action" @click="goStatistics">
                <span class="quick-copy"><strong>教学统计</strong><small>分析课程学习数据</small></span>
              </el-button>
            </PermissionGate>
            <PermissionGate :permission="PERMISSIONS.quizTake">
              <el-button class="quick-action" @click="goQuizCenter">
                <span class="quick-copy"><strong>测验中心</strong><small>查看与参与测验</small></span>
              </el-button>
            </PermissionGate>
          </div>
        </section>
      </div>
    </template>
  </main>
</template>

<style scoped>
.lecturer-dashboard {
  min-width: 0;
}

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
  grid-template-columns: repeat(6, minmax(0, 1fr));
  gap: 14px;
}

.dashboard-metrics :deep(.metric-card) {
  transition: border-color 0.18s ease, box-shadow 0.18s ease;
}

.dashboard-metrics :deep(.metric-card:hover) {
  border-color: color-mix(in srgb, var(--elp-primary) 25%, var(--elp-border));
  box-shadow: var(--elp-shadow);
}

.metric-placeholder,
.panel-placeholder {
  border: 1px solid var(--elp-border);
  border-radius: var(--elp-radius);
  background: linear-gradient(100deg, var(--elp-bg), var(--elp-border), var(--elp-bg));
  background-size: 220% 100%;
  animation: dashboard-shimmer 1.5s ease-in-out infinite;
}

.metric-placeholder {
  height: 126px;
}

.panel-placeholder {
  height: 220px;
}

.table-placeholder {
  height: 360px;
}

.recent-panel {
  min-width: 0;
}

.recent-toolbar .panel-heading {
  margin-bottom: 0;
}

.recent-panel :deep(.el-table) {
  --el-table-header-bg-color: var(--elp-surface-soft);
}

.course-cell {
  display: flex;
  min-width: 0;
  align-items: center;
  gap: 12px;
}

.course-cell :deep(.cover-image) {
  width: 88px;
  height: 50px;
  min-height: 50px;
  flex: 0 0 88px;
}

.course-cell-copy {
  display: grid;
  min-width: 0;
  gap: 4px;
}

.course-cell-copy strong {
  overflow: hidden;
  color: var(--elp-navy);
  font-size: 14px;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.course-cell-meta {
  overflow: hidden;
  color: var(--elp-muted);
  font-size: 11px;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.table-empty {
  border: 0;
  border-radius: 0;
  box-shadow: none;
}

.dashboard-bottom {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: 18px;
  align-items: start;
}

.todo-panel,
.feedback-panel,
.quick-panel {
  min-width: 0;
  padding: 22px;
}

.todo-total {
  display: grid;
  width: 38px;
  height: 38px;
  flex: 0 0 auto;
  place-items: center;
  border-radius: 12px;
  background: var(--elp-primary-soft);
  color: var(--elp-primary-dark);
  font-size: 16px;
  font-weight: 750;
}

.todo-list,
.feedback-list,
.quick-actions {
  display: grid;
  gap: 10px;
}

.todo-item,
.feedback-item {
  display: flex;
  width: 100%;
  min-width: 0;
  align-items: center;
  justify-content: space-between;
  gap: 14px;
  padding: 13px 14px;
  border: 1px solid var(--elp-border);
  border-radius: 12px;
  background: var(--elp-surface-soft);
  color: var(--elp-text);
  text-align: left;
}

.todo-item {
  cursor: pointer;
  transition: border-color 0.18s ease, background-color 0.18s ease;
}

.todo-item:hover,
.feedback-item:hover {
  border-color: color-mix(in srgb, var(--elp-primary) 35%, var(--elp-border));
  background: var(--elp-primary-soft);
}

.todo-copy,
.quick-copy,
.feedback-copy {
  display: grid;
  min-width: 0;
  gap: 3px;
}

.todo-copy strong,
.quick-copy strong,
.feedback-copy strong {
  font-size: 13px;
  font-weight: 650;
}

.todo-copy small,
.quick-copy small,
.feedback-copy p {
  color: var(--elp-muted);
  font-size: 11px;
  line-height: 1.6;
}

.feedback-copy p {
  display: -webkit-box;
  margin: 0;
  overflow: hidden;
  -webkit-box-orient: vertical;
  -webkit-line-clamp: 2;
}

.todo-count {
  display: grid;
  width: 30px;
  height: 30px;
  flex: 0 0 auto;
  place-items: center;
  border-radius: 50%;
  background: var(--elp-surface);
  color: var(--elp-primary-dark);
  font-size: 13px;
  font-weight: 700;
  box-shadow: 0 0 0 1px var(--elp-border);
}

.quick-action {
  width: 100%;
  height: auto;
  min-height: 56px;
  justify-content: flex-start;
  padding: 11px 14px;
  border-color: var(--elp-border);
  background: var(--elp-surface);
}

.quick-action:hover {
  border-color: color-mix(in srgb, var(--elp-primary) 35%, var(--elp-border));
  background: var(--elp-primary-soft);
  color: var(--elp-primary-dark);
}

.quick-copy {
  text-align: left;
}

.compact-empty {
  padding: 28px 20px;
}

@keyframes dashboard-shimmer {
  0% { background-position: 100% 0; }
  100% { background-position: -100% 0; }
}

@media (max-width: 1240px) {
  .metric-grid {
    grid-template-columns: repeat(3, minmax(0, 1fr));
  }

  .dashboard-bottom {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }

  .quick-panel {
    grid-column: 1 / -1;
  }

  .quick-actions {
    grid-template-columns: repeat(3, minmax(0, 1fr));
  }
}

@media (max-width: 820px) {
  .dashboard-bottom,
  .quick-actions {
    grid-template-columns: 1fr;
  }

  .quick-panel {
    grid-column: auto;
  }
}

@media (max-width: 640px) {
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

  .todo-panel,
  .feedback-panel,
  .quick-panel {
    padding: 18px;
  }
}

@media (max-width: 460px) {
  .metric-grid {
    grid-template-columns: 1fr;
  }
}

@media (prefers-reduced-motion: reduce) {
  .metric-placeholder,
  .panel-placeholder {
    animation: none;
  }

  .dashboard-metrics :deep(.metric-card),
  .todo-item {
    transition: none;
  }
}
</style>
