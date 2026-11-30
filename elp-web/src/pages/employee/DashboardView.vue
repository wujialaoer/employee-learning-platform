<script setup lang="ts">
import { computed, onMounted, ref, watch } from 'vue'
import { useRouter } from 'vue-router'

import { loginLocation } from '@/api/auth/redirect'
import { isSessionLost } from '@/api/auth/auth'
import type { LearningAction } from '@/api/courses/types'
import { getLearningDashboard } from '@/api/learning/dashboard'
import type { LearningDashboardData } from '@/api/learning/types'
import { describeManagementError } from '@/api/management/courses'
import LearningCourseCard from '@/components/course/LearningCourseCard.vue'
import { PERMISSIONS } from '@/router/modules/permissions'
import { useUserStore } from '@/stores/user'

const router = useRouter()
const userStore = useUserStore()
const dashboard = ref<LearningDashboardData | null>(null)
const loading = ref(false)
const errorMessage = ref('')
const statusText = ref('正在加载学习工作台……')
const continueCoverFailed = ref(false)

const displayName = computed(
  () => dashboard.value?.user.displayName || userStore.user?.displayName || userStore.user?.username || '学员',
)

watch(
  () => dashboard.value?.continueLearning?.cover.url,
  () => {
    continueCoverFailed.value = false
  },
)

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

function actionLabel(action: LearningAction): string {
  if (action === 'REVIEW') return '复习课程'
  if (action === 'START') return '开始学习'
  return '继续学习'
}

function formatPosition(seconds: number): string {
  const total = Math.max(0, Math.floor(seconds))
  const minutes = Math.floor(total / 60)
  const remaining = total % 60
  return `${String(minutes).padStart(2, '0')}:${String(remaining).padStart(2, '0')}`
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
    <header class="page-heading">
      <div class="page-heading-copy">
        <h1>学习工作台</h1>
        <p class="muted">{{ displayName }}，欢迎回来。查看学习概况，继续你的课程学习。</p>
      </div>
      <div class="page-actions">
        <el-button @click="goMyLearning">我的学习</el-button>
        <el-button
          v-if="userStore.hasPermission(PERMISSIONS.quizTake)"
          type="primary"
          plain
          @click="goQuizCenter"
        >
          测验中心
        </el-button>
      </div>
    </header>

    <p class="page-status" role="status" aria-live="polite">{{ statusText }}</p>
    <el-alert
      v-if="errorMessage"
      class="error-alert"
      type="error"
      :closable="false"
      show-icon
      title="学习工作台加载失败"
      :description="errorMessage"
    >
      <el-button type="primary" plain :loading="loading" @click="loadDashboard">重新加载</el-button>
    </el-alert>

    <div v-if="loading && !dashboard" class="dashboard-loading" aria-hidden="true">
      <div class="skeleton-summary">
        <span v-for="placeholder in 3" :key="placeholder"></span>
      </div>
      <div class="skeleton-continue">
        <span class="skeleton-continue-cover"></span>
        <span class="skeleton-continue-copy"></span>
      </div>
    </div>

    <template v-else-if="dashboard">
      <section class="summary-grid" aria-label="学习数量摘要">
        <article class="summary-card">
          <span class="summary-icon" aria-hidden="true">
            <svg viewBox="0 0 24 24">
              <path d="M4 5.5A2.5 2.5 0 0 1 6.5 3H11v16H6.5A2.5 2.5 0 0 0 4 21.5v-16ZM20 5.5A2.5 2.5 0 0 0 17.5 3H13v16h4.5a2.5 2.5 0 0 1 2.5 2.5v-16Z" />
            </svg>
          </span>
          <span class="summary-copy">
            <strong>{{ dashboard.summary.learningCourseCount }}</strong>
            <span>学习中课程</span>
          </span>
        </article>
        <article class="summary-card">
          <span class="summary-icon navy" aria-hidden="true">
            <svg viewBox="0 0 24 24">
              <circle cx="12" cy="12" r="9" />
              <path d="m8 12 2.5 2.5L16 9" />
            </svg>
          </span>
          <span class="summary-copy">
            <strong>{{ dashboard.summary.completedCourseCount }}</strong>
            <span>已完成课程</span>
          </span>
        </article>
        <article class="summary-card">
          <span class="summary-icon dark" aria-hidden="true">
            <svg viewBox="0 0 24 24">
              <rect x="3" y="5" width="13" height="14" rx="2" />
              <path d="m16 10 5-3v10l-5-3" />
            </svg>
          </span>
          <span class="summary-copy">
            <strong>{{ dashboard.summary.completedVideoCount }}</strong>
            <span>已完成视频</span>
          </span>
        </article>
      </section>

      <section class="continue-section" aria-labelledby="continue-title">
        <div class="section-heading">
          <div>
            <span class="section-kicker">学习节奏</span>
            <h2 id="continue-title">继续学习</h2>
          </div>
          <span v-if="dashboard.continueLearning" class="section-note">从上次离开的地方继续</span>
        </div>

        <el-card v-if="dashboard.continueLearning" class="continue-card" shadow="never">
          <div class="continue-cover">
            <img
              v-if="dashboard.continueLearning.cover.url && !continueCoverFailed"
              :src="dashboard.continueLearning.cover.url"
              alt=""
              @error="continueCoverFailed = true"
            />
            <span v-else class="continue-placeholder">
              <svg viewBox="0 0 24 24" aria-hidden="true">
                <path d="M4 5.5A2.5 2.5 0 0 1 6.5 3H11v16H6.5A2.5 2.5 0 0 0 4 21.5v-16Z" />
                <path d="M20 5.5A2.5 2.5 0 0 0 17.5 3H13v16h4.5a2.5 2.5 0 0 1 2.5 2.5v-16Z" />
              </svg>
              暂无封面
            </span>
            <span class="continue-cover-badge">
              {{ dashboard.continueLearning.action === 'REVIEW' ? '复习' : '继续' }}
            </span>
          </div>
          <div class="continue-copy">
            <span class="continue-eyebrow">
              {{ dashboard.continueLearning.action === 'REVIEW' ? '复习内容' : '下一节视频' }}
            </span>
            <h3>{{ dashboard.continueLearning.courseTitle }}</h3>
            <div class="next-video">
              <span>{{ dashboard.continueLearning.action === 'REVIEW' ? '复习章节' : '视频内容' }}</span>
              <strong>{{ dashboard.continueLearning.videoTitle }}</strong>
            </div>
            <p class="continue-meta">
              <svg viewBox="0 0 24 24" aria-hidden="true">
                <circle cx="12" cy="12" r="9" />
                <path d="M12 7v5l3 2" />
              </svg>
              上次位置 {{ formatPosition(dashboard.continueLearning.lastPositionSec) }}
            </p>
            <div class="continue-actions">
              <el-button
                type="primary"
                @click="continueLearning(dashboard.continueLearning.courseId)"
              >
                {{ actionLabel(dashboard.continueLearning.action) }}
              </el-button>
              <el-button text @click="openDetail(dashboard.continueLearning.courseId)">查看课程详情</el-button>
            </div>
          </div>
        </el-card>

        <el-card v-else class="continue-card continue-empty" shadow="never">
          <span class="empty-icon" aria-hidden="true">
            <svg viewBox="0 0 24 24">
              <path d="M4 5.5A2.5 2.5 0 0 1 6.5 3H11v16H6.5A2.5 2.5 0 0 0 4 21.5v-16Z" />
              <path d="M20 5.5A2.5 2.5 0 0 0 17.5 3H13v16h4.5a2.5 2.5 0 0 1 2.5 2.5v-16Z" />
            </svg>
          </span>
          <div class="continue-empty-copy">
            <h3>还没有学习记录</h3>
            <p>前往课程中心选择一门课程开始学习。</p>
          </div>
          <el-button type="primary" @click="goCenter">前往课程中心</el-button>
        </el-card>
      </section>

      <section class="recent-section" aria-labelledby="recent-title">
        <div class="section-heading">
          <h2 id="recent-title">最近学习</h2>
          <RouterLink class="section-link" to="/my-learning">
            查看全部
            <span aria-hidden="true">→</span>
          </RouterLink>
        </div>
        <div v-if="dashboard.recentCourses.length" class="recent-grid">
          <LearningCourseCard
            v-for="item in dashboard.recentCourses"
            :key="item.courseId"
            :item="item"
            @action="continueLearning"
            @detail="openDetail"
          />
        </div>
        <div v-else class="page-empty recent-empty">暂无最近学习课程，开始学习后会显示在这里。</div>
      </section>
    </template>
  </main>
</template>

<style scoped>
.learning-dashboard {
  --el-color-primary: var(--elp-primary, #2563eb);
  --el-text-color-regular: var(--elp-text, #172033);
  --el-border-color: var(--elp-border, #e5eaf2);
  min-width: 0;
}

.page-status {
  min-height: 20px;
  margin: 0;
  color: var(--elp-muted, #64748b);
  font-size: 13px;
}

.error-alert {
  border-radius: 12px;
}

.summary-grid {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: 16px;
}

.summary-card {
  display: flex;
  min-width: 0;
  align-items: center;
  gap: 14px;
  padding: 20px;
  border: 1px solid var(--elp-border, #e5eaf2);
  border-radius: var(--elp-radius, 16px);
  background: var(--elp-surface, #fff);
  box-shadow: var(--elp-shadow-soft, 0 4px 16px rgb(15 23 42 / 5%));
}

.summary-icon {
  display: grid;
  width: 44px;
  height: 44px;
  flex: 0 0 auto;
  place-items: center;
  border-radius: 13px;
  background: color-mix(in srgb, var(--elp-primary, #2563eb) 10%, var(--elp-surface, #fff));
  color: var(--elp-primary, #2563eb);
}

.summary-icon.navy {
  background: color-mix(in srgb, var(--elp-navy, #101d3f) 8%, var(--elp-surface, #fff));
  color: var(--elp-navy, #101d3f);
}

.summary-icon.dark {
  background: color-mix(in srgb, var(--elp-primary-dark, #1d4ed8) 9%, var(--elp-surface, #fff));
  color: var(--elp-primary-dark, #1d4ed8);
}

.summary-icon svg,
.continue-meta svg,
.empty-icon svg {
  flex-shrink: 0;
  fill: none;
  stroke: currentColor;
  stroke-linecap: round;
  stroke-linejoin: round;
  stroke-width: 1.7;
}

.summary-icon svg {
  width: 22px;
  height: 22px;
}

.summary-copy {
  display: grid;
  min-width: 0;
  gap: 3px;
}

.summary-copy strong {
  color: var(--elp-navy, #101d3f);
  font-size: 28px;
  line-height: 1.2;
}

.summary-copy > span {
  overflow: hidden;
  color: var(--elp-muted, #64748b);
  font-size: 12px;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.continue-section,
.recent-section {
  display: grid;
  gap: 14px;
}

.section-heading {
  display: flex;
  align-items: flex-end;
  justify-content: space-between;
  gap: 12px;
}

.section-heading h2 {
  margin: 0;
  color: var(--elp-navy, #101d3f);
  font-size: 19px;
  line-height: 1.4;
}

.section-kicker {
  display: block;
  margin-bottom: 3px;
  color: var(--elp-primary, #2563eb);
  font-size: 11px;
  font-weight: 600;
  letter-spacing: 0.08em;
}

.section-note {
  color: var(--elp-muted, #64748b);
  font-size: 12px;
}

.continue-card {
  overflow: hidden;
  border-color: var(--elp-border, #e5eaf2);
  border-radius: var(--elp-radius, 16px);
  background: var(--elp-surface, #fff);
  box-shadow: var(--elp-shadow-soft, 0 4px 16px rgb(15 23 42 / 5%));
}

.continue-card :deep(.el-card__body) {
  display: grid;
  grid-template-columns: 260px minmax(0, 1fr);
  align-items: center;
  gap: 26px;
  padding: 22px;
}

.continue-cover {
  position: relative;
  display: grid;
  aspect-ratio: 16 / 10;
  place-items: center;
  overflow: hidden;
  border-radius: 12px;
  background: var(--elp-bg, #f5f7fb);
  color: var(--elp-muted, #64748b);
}

.continue-cover img {
  width: 100%;
  height: 100%;
  object-fit: cover;
}

.continue-placeholder {
  display: grid;
  place-items: center;
  gap: 7px;
  font-size: 12px;
}

.continue-placeholder svg {
  width: 34px;
  height: 34px;
  fill: none;
  stroke: currentColor;
  stroke-linecap: round;
  stroke-linejoin: round;
  stroke-width: 1.5;
  opacity: 0.65;
}

.continue-cover-badge {
  position: absolute;
  top: 10px;
  left: 10px;
  padding: 5px 9px;
  border-radius: 999px;
  background: var(--elp-primary, #2563eb);
  color: var(--elp-surface, #fff);
  font-size: 11px;
  font-weight: 600;
}

.continue-copy {
  min-width: 0;
}

.continue-eyebrow {
  color: var(--elp-primary, #2563eb);
  font-size: 11px;
  font-weight: 600;
  letter-spacing: 0.08em;
}

.continue-copy h3 {
  margin: 7px 0 0;
  overflow: hidden;
  color: var(--elp-navy, #101d3f);
  font-size: 22px;
  line-height: 1.45;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.next-video {
  display: grid;
  gap: 4px;
  margin-top: 14px;
  padding: 12px 14px;
  border: 1px solid var(--elp-border, #e5eaf2);
  border-radius: 11px;
  background: var(--elp-surface-soft, #f8fafc);
}

.next-video span {
  color: var(--elp-muted, #64748b);
  font-size: 11px;
}

.next-video strong {
  overflow: hidden;
  color: var(--elp-text, #172033);
  font-size: 14px;
  font-weight: 600;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.continue-meta {
  display: flex;
  align-items: center;
  gap: 6px;
  margin: 12px 0 0;
  color: var(--elp-muted, #64748b);
  font-size: 12px;
}

.continue-meta svg {
  width: 14px;
  height: 14px;
}

.continue-actions {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 12px;
  margin-top: 17px;
}

.continue-empty :deep(.el-card__body) {
  display: flex;
  align-items: center;
  gap: 16px;
}

.empty-icon {
  display: grid;
  width: 50px;
  height: 50px;
  flex: 0 0 auto;
  place-items: center;
  border-radius: 14px;
  background: color-mix(in srgb, var(--elp-primary, #2563eb) 9%, var(--elp-surface, #fff));
  color: var(--elp-primary, #2563eb);
}

.empty-icon svg {
  width: 25px;
  height: 25px;
}

.continue-empty-copy {
  min-width: 0;
  flex: 1;
}

.continue-empty-copy h3 {
  margin: 0;
  color: var(--elp-text, #172033);
  font-size: 17px;
}

.continue-empty-copy p {
  margin: 6px 0 0;
  color: var(--elp-muted, #64748b);
  font-size: 13px;
  line-height: 1.6;
}

.section-link {
  display: inline-flex;
  align-items: center;
  gap: 5px;
  color: var(--elp-primary-dark, #1d4ed8);
  font-size: 13px;
  font-weight: 600;
  text-decoration: none;
}

.section-link:hover {
  color: var(--elp-primary, #2563eb);
}

.recent-grid {
  display: grid;
  grid-template-columns: repeat(4, minmax(0, 1fr));
  gap: 18px;
}

.recent-empty {
  display: grid;
  justify-items: center;
  color: var(--elp-muted, #64748b);
  font-size: 13px;
}

.dashboard-loading {
  display: grid;
  gap: 18px;
}

.skeleton-summary {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: 16px;
}

.skeleton-summary > span,
.skeleton-continue-cover,
.skeleton-continue-copy {
  background: linear-gradient(
    100deg,
    var(--elp-bg, #f5f7fb) 20%,
    color-mix(in srgb, var(--elp-border, #e5eaf2) 55%, var(--elp-surface, #fff)) 45%,
    var(--elp-bg, #f5f7fb) 70%
  );
  background-size: 220% 100%;
  animation: skeleton-shimmer 1.5s ease-in-out infinite;
}

.skeleton-summary > span {
  height: 92px;
  border: 1px solid var(--elp-border, #e5eaf2);
  border-radius: var(--elp-radius, 16px);
  background-color: var(--elp-surface, #fff);
}

.skeleton-continue {
  display: grid;
  grid-template-columns: 260px minmax(0, 1fr);
  gap: 26px;
  padding: 22px;
  border: 1px solid var(--elp-border, #e5eaf2);
  border-radius: var(--elp-radius, 16px);
  background: var(--elp-surface, #fff);
}

.skeleton-continue-cover {
  aspect-ratio: 16 / 10;
  border-radius: 12px;
}

.skeleton-continue-copy {
  min-height: 140px;
  border-radius: 12px;
}

@keyframes skeleton-shimmer {
  0% {
    background-position: 100% 0;
  }
  100% {
    background-position: -100% 0;
  }
}

@media (max-width: 1180px) {
  .recent-grid {
    grid-template-columns: repeat(3, minmax(0, 1fr));
  }

  .continue-card :deep(.el-card__body),
  .skeleton-continue {
    grid-template-columns: 220px minmax(0, 1fr);
    gap: 20px;
  }
}

@media (max-width: 820px) {
  .recent-grid {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }

  .continue-card :deep(.el-card__body),
  .skeleton-continue {
    grid-template-columns: 1fr;
  }

  .continue-cover {
    max-height: 280px;
  }
}

@media (max-width: 680px) {
  .summary-grid,
  .skeleton-summary {
    grid-template-columns: 1fr;
  }

  .continue-empty :deep(.el-card__body) {
    align-items: flex-start;
    flex-wrap: wrap;
  }

  .continue-empty-copy {
    min-width: calc(100% - 70px);
  }

  .continue-copy h3 {
    white-space: normal;
  }
}

@media (max-width: 520px) {
  .recent-grid {
    grid-template-columns: 1fr;
  }

  .section-note {
    display: none;
  }
}

@media (prefers-reduced-motion: reduce) {
  .skeleton-summary > span,
  .skeleton-continue-cover,
  .skeleton-continue-copy {
    animation: none;
  }
}
</style>
