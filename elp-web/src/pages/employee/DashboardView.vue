<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'

import { loginLocation } from '@/api/auth/redirect'
import { isSessionLost } from '@/api/auth/auth'
import type { LearningAction } from '@/api/courses/types'
import { getLearningDashboard } from '@/api/learning/dashboard'
import type { ContinueLearningData, LearningDashboardData } from '@/api/learning/types'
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

function actionBadge(action: LearningAction): string {
  if (action === 'REVIEW') return '复习'
  if (action === 'START') return '开始'
  return '继续'
}

function actionTagType(action: LearningAction): 'primary' | 'info' | 'success' {
  if (action === 'REVIEW') return 'success'
  if (action === 'START') return 'info'
  return 'primary'
}

function continueDescription(item: ContinueLearningData): string {
  if (item.action === 'REVIEW') return '全部视频已完成 · 再次播放默认从头开始'
  if (item.action === 'START') return '尚未开始学习 · 首次进入将创建学习会话'
  return `下一节：${item.videoTitle} · 上次位置 ${formatPosition(item.lastPositionSec)}`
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
  <main class="learning-dashboard">
    <header class="page-heading">
      <div class="page-heading-copy">
        <h1>学习工作台</h1>
        <p class="muted">{{ displayName }}，欢迎回来。查看学习概况，继续你的课程学习。</p>
      </div>
      <div class="page-actions">
        <el-button @click="goMyLearning">我的学习</el-button>
        <el-button v-if="userStore.hasPermission(PERMISSIONS.quizTake)" @click="goQuizCenter">测验中心</el-button>
      </div>
    </header>

    <p class="sr-only" role="status" aria-live="polite">{{ statusText }}</p>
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

    <div v-if="loading && !dashboard" class="dashboard-loading" aria-hidden="true">
      <div class="ui-metrics">
        <div v-for="placeholder in 3" :key="placeholder" class="ui-metric skeleton-metric"></div>
      </div>
      <div class="ui-card">
        <div class="ui-card-h"><span class="skeleton-line title"></span></div>
        <div class="ui-card-b"><span class="skeleton-line"></span></div>
      </div>
    </div>

    <template v-else-if="dashboard">
      <section class="ui-metrics" aria-label="学习数量摘要">
        <article class="ui-metric">
          <div class="ui-lb">学习中课程</div>
          <div class="ui-vl">{{ dashboard.summary.learningCourseCount }}</div>
          <div class="ui-sb">按服务端学习状态统计</div>
          <RouterLink class="ui-lk" to="/my-learning">查看我的学习</RouterLink>
        </article>
        <article class="ui-metric">
          <div class="ui-lb">已完成课程</div>
          <div class="ui-vl">{{ dashboard.summary.completedCourseCount }}</div>
          <div class="ui-sb">按服务端完成状态累计，不回退</div>
          <RouterLink class="ui-lk" to="/my-learning">查看我的学习</RouterLink>
        </article>
        <article class="ui-metric">
          <div class="ui-lb">已完成视频</div>
          <div class="ui-vl">{{ dashboard.summary.completedVideoCount }}</div>
          <div class="ui-sb">跨课程累计已完成视频数</div>
          <RouterLink class="ui-lk" to="/my-learning">查看我的学习</RouterLink>
        </article>
      </section>

      <section class="ui-card" aria-labelledby="continue-title">
        <div class="ui-card-h">
          <h2 id="continue-title">继续学习</h2>
          <span v-if="dashboard.continueLearning" class="ui-meta">从上次离开的地方继续</span>
        </div>

        <div v-if="dashboard.continueLearning" class="ui-lrow continue-row">
          <div class="continue-cover">
            <img
              v-if="dashboard.continueLearning.cover.url && !continueCoverFailed"
              :src="dashboard.continueLearning.cover.url"
              alt=""
              @error="continueCoverFailed = true"
            />
            <span v-else aria-hidden="true">▣</span>
          </div>
          <div class="continue-copy">
            <div class="ui-tt">
              <span class="continue-title">{{ dashboard.continueLearning.courseTitle }}</span>
              <el-tag size="small" :type="actionTagType(dashboard.continueLearning.action)">
                {{ actionBadge(dashboard.continueLearning.action) }}
              </el-tag>
            </div>
            <div class="ui-ds">{{ continueDescription(dashboard.continueLearning) }}</div>
          </div>
          <div class="ui-sp"></div>
          <el-button type="primary" size="small" @click="continueLearning(dashboard.continueLearning.courseId)">
            {{ actionLabel(dashboard.continueLearning.action) }}
          </el-button>
          <el-button link type="primary" @click="openDetail(dashboard.continueLearning.courseId)">
            查看课程详情
          </el-button>
        </div>

        <div v-else class="continue-empty">
          <div>
            <h3>还没有学习记录</h3>
            <p>前往课程中心选择一门课程开始学习。</p>
          </div>
          <el-button type="primary" @click="goCenter">前往课程中心</el-button>
        </div>
      </section>

      <section aria-labelledby="recent-title">
        <div class="section-heading">
          <div>
            <h2 id="recent-title">最近学习</h2>
            <p>按最近学习时间排序的课程。</p>
          </div>
          <RouterLink class="ui-link" to="/my-learning">
            查看全部
            <span aria-hidden="true">→</span>
          </RouterLink>
        </div>
        <div v-if="dashboard.recentCourses.length" class="ui-grid-c recent-grid">
          <LearningCourseCard
            v-for="item in dashboard.recentCourses"
            :key="item.courseId"
            :item="item"
            @action="continueLearning"
            @detail="openDetail"
          />
        </div>
        <div v-else class="ui-empty">暂无最近学习课程，开始学习后会显示在这里。</div>
      </section>
    </template>
  </main>
</template>
<style scoped>
/* 设计稿 03-学员工作台：页头 + 3 张指标卡 + “继续学习”行列表 + 4 列“最近学习”卡片 */
.learning-dashboard {
  min-width: 0;
}

.dashboard-loading {
  display: grid;
  gap: 16px;
}

.skeleton-metric {
  height: 104px;
  background: var(--elp-hairline);
}

.skeleton-line {
  display: block;
  height: 14px;
  border-radius: 4px;
  background: var(--elp-hairline);
}

.skeleton-line.title {
  width: 96px;
}

.ui-metrics {
  grid-template-columns: repeat(3, minmax(0, 1fr));
}

.continue-cover {
  display: flex;
  flex: none;
  align-items: center;
  justify-content: center;
  width: 72px;
  height: 44px;
  overflow: hidden;
  border-radius: var(--elp-radius-sm);
  background: linear-gradient(135deg, #e8efff, #f4f8ff);
  color: #9db8e8;
  font-size: 18px;
}

.continue-cover img {
  width: 100%;
  height: 100%;
  object-fit: cover;
}

.continue-copy {
  min-width: 0;
}

.continue-title {
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.continue-copy .ui-tt {
  min-width: 0;
}

.continue-copy .ui-tt .el-tag {
  flex: none;
}

.ui-ds {
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.continue-empty {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 16px;
  padding: 16px 20px;
}

.continue-empty h3 {
  margin: 0;
  color: var(--elp-text);
  font-size: 14px;
  font-weight: 500;
}

.continue-empty p {
  margin: 4px 0 0;
  color: var(--elp-muted);
  font-size: 13px;
}

.recent-grid {
  margin-top: 16px;
}

@media (max-width: 760px) {
  .ui-metrics {
    grid-template-columns: minmax(0, 1fr);
  }

  .continue-row {
    flex-wrap: wrap;
  }

  .continue-row .ui-sp {
    display: none;
  }

  .continue-copy {
    flex: 1 1 200px;
  }
}
</style>
