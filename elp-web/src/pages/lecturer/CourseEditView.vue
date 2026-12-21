<script setup lang="ts">
import { computed, onMounted, reactive, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'

import { loginLocation } from '@/api/auth/redirect'
import { isSessionLost } from '@/api/auth/auth'
import {
  createCourse,
  describeManagementError,
  getCourse,
  getEnabledCategories,
  newIdempotencyKey,
  submitCourse,
  updateCourse,
} from '@/api/management/courses'
import type {
  CategoryData,
  CourseDetailData,
  CourseFormValue,
  CreateCoursePayload,
  UpdateCoursePayload,
} from '@/api/management/types'
import ChapterVideoTab from '@/components/course/ChapterVideoTab.vue'
import CourseBasicForm from '@/components/course/CourseBasicForm.vue'
import QuizSettingsTab from '@/components/quiz/QuizSettingsTab.vue'
import { PERMISSIONS } from '@/router/modules/permissions'
import { useUserStore } from '@/stores/user'

const route = useRoute()
const router = useRouter()
const userStore = useUserStore()
const courseId = ref('')
const detail = ref<CourseDetailData | null>(null)
const categories = ref<CategoryData[]>([])
const version = ref(0)
const idempotencyKey = ref(newIdempotencyKey())
const createPayloadFingerprint = ref<string | null>(null)
const createConfirmationPending = ref(false)
const loading = ref(false)
const submitting = ref(false)
const errorMessage = ref('')
const conflict = ref(false)
const statusText = ref('正在加载课程资料……')
const form = reactive<CourseFormValue>({
  title: '',
  categoryId: '',
  summary: '',
  sensitivity: 'NORMAL',
  lecturerId: '',
})

const isCreate = ref(true)
const canAssignLecturer = ref(false)
const submittingReview = ref(false)
const submitReviewKey = ref(newIdempotencyKey())
const canSubmitReview = computed(() => detail.value?.capabilities.canSubmit === true)
const statusLabels: Record<CourseDetailData['status'], string> = {
  DRAFT: '草稿',
  PENDING_REVIEW: '待审核',
  PUBLISHED: '已发布',
  REJECTED: '已驳回',
  OFFLINE: '已下架',
}
const statusTypes: Record<CourseDetailData['status'], 'info' | 'warning' | 'success' | 'danger'> = {
  DRAFT: 'info',
  PENDING_REVIEW: 'warning',
  PUBLISHED: 'success',
  REJECTED: 'danger',
  OFFLINE: 'info',
}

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

function mergeCurrentCategory(current: CategoryData | undefined): void {
  if (!current || categories.value.some((category) => category.id === current.id)) return
  categories.value = [...categories.value, current]
}

async function loadCategories(): Promise<void> {
  try {
    categories.value = await getEnabledCategories()
    if (isCreate.value && !form.categoryId && categories.value[0]) {
      form.categoryId = categories.value[0].id
    }
    mergeCurrentCategory(detail.value?.category as CategoryData | undefined)
  } catch (error) {
    errorMessage.value = describeManagementError(error).message
  }
}

function applyDetail(data: CourseDetailData, preserveDraft: boolean): void {
  detail.value = data
  version.value = data.version
  if (!preserveDraft) {
    form.title = data.title
    form.categoryId = data.categoryId
    form.summary = data.summary
    form.sensitivity = data.sensitivity
    form.lecturerId = data.lecturer.id
  }
}

async function loadCourse(preserveDraft = false): Promise<void> {
  if (!courseId.value) return
  loading.value = true
  errorMessage.value = ''
  conflict.value = false
  statusText.value = '正在加载课程资料……'
  try {
    const data = await getCourse(courseId.value)
    applyDetail(data, preserveDraft)
    mergeCurrentCategory(data.category as CategoryData)
    statusText.value = preserveDraft
      ? '已加载最新课程版本，当前表单草稿已保留。'
      : '课程资料已加载。'
  } catch (error) {
    if (isSessionLost(error)) {
      userStore.clearSession()
      await router.replace(loginLocation(courseId.value ? `/lecturer/courses/${courseId.value}/edit` : '/lecturer/courses/new'))
      return
    }
    const display = describeManagementError(error)
    if (display.code === 'COURSE_NOT_FOUND') {
      await router.replace('/404')
      return
    }
    if (display.code === 'FORBIDDEN') {
      await router.replace('/403')
      return
    }
    errorMessage.value = display.message
    statusText.value = '课程资料加载失败，请重试。'
  } finally {
    loading.value = false
  }
}

function updateForm(value: CourseFormValue): void {
  Object.assign(form, value)
}

function fingerprintCreatePayload(payload: CreateCoursePayload): string {
  return JSON.stringify(payload, Object.keys(payload).sort())
}

function rotateCreateKey(fingerprint: string): void {
  idempotencyKey.value = newIdempotencyKey()
  createPayloadFingerprint.value = fingerprint
}

async function handleCurriculumChanged(courseVersion?: number): Promise<void> {
  if (courseVersion !== undefined && detail.value) {
    detail.value = { ...detail.value, version: courseVersion }
    version.value = courseVersion
  }
  await loadCourse(true)
}

function syncRoute(): void {
  const nextCourseId = typeof route.params.courseId === 'string' ? route.params.courseId : ''
  const nextIsCreate = nextCourseId.length === 0
  if (nextCourseId === courseId.value && nextIsCreate === isCreate.value) return
  courseId.value = nextCourseId
  isCreate.value = nextIsCreate
  canAssignLecturer.value = userStore.hasPermission(PERMISSIONS.courseManageAll)
  detail.value = null
  version.value = 0
  form.title = ''
  form.categoryId = categories.value[0]?.id ?? ''
  form.summary = ''
  form.sensitivity = 'NORMAL'
  form.lecturerId = ''
  idempotencyKey.value = newIdempotencyKey()
  createPayloadFingerprint.value = null
  createConfirmationPending.value = false
  submitReviewKey.value = newIdempotencyKey()
  if (isCreate.value) {
    statusText.value = '请填写课程基本信息。'
  } else {
    void loadCourse()
  }
}

async function handleSubmit(payload: CreateCoursePayload | UpdateCoursePayload): Promise<void> {
  if (submitting.value) return
  submitting.value = true
  errorMessage.value = ''
  conflict.value = false
  statusText.value = isCreate.value ? '正在创建课程，请稍候……' : '正在保存课程，请稍候……'

  try {
    if (isCreate.value && !('version' in payload)) {
      const fingerprint = fingerprintCreatePayload(payload)
      if (createConfirmationPending.value) {
        const confirmed = window.confirm(
          '上次已生成新的幂等键但未重新发起创建。继续可能产生重复课程，是否确认使用新键创建？',
        )
        if (!confirmed) {
          statusText.value = '已取消重新创建，当前草稿已保留。'
          return
        }
        createConfirmationPending.value = false
        createPayloadFingerprint.value = fingerprint
      }
      if (createPayloadFingerprint.value === null) {
        createPayloadFingerprint.value = fingerprint
      } else if (createPayloadFingerprint.value !== fingerprint) {
        const confirmed = window.confirm(
          '创建内容已变化，将使用新的幂等键重新创建。若上次请求实际已成功，可能创建重复课程，是否继续？',
        )
        if (!confirmed) {
          statusText.value = '已取消重新创建，当前草稿已保留。'
          return
        }
        rotateCreateKey(fingerprint)
      }

      let created: CourseDetailData
      try {
        created = await createCourse(payload, idempotencyKey.value)
      } catch (createError) {
        if (describeManagementError(createError).code !== 'IDEMPOTENCY_CONFLICT') throw createError
        rotateCreateKey(fingerprint)
        const confirmed = window.confirm(
          '服务端检测到该幂等键已用于不同内容。使用新键重新创建可能产生重复课程，是否继续？',
        )
        if (!confirmed) {
          createConfirmationPending.value = true
          statusText.value = '已生成新的幂等键；请再次点击创建并确认后重新发起。'
          return
        }
        createConfirmationPending.value = false
        created = await createCourse(payload, idempotencyKey.value)
      }
      statusText.value = '课程创建成功。'
      await router.replace(`/lecturer/courses/${created.id}/edit`)
      return
    }
    if (!isCreate.value && 'version' in payload) {
      const updated = await updateCourse(courseId.value, payload)
      applyDetail(updated, false)
      statusText.value = '课程基本信息已保存。'
      return
    }
    throw new Error('课程提交模式不匹配')
  } catch (error) {
    if (isSessionLost(error)) {
      userStore.clearSession()
      await router.replace(loginLocation(route.fullPath))
      return
    }
    const display = describeManagementError(error)
    errorMessage.value = display.message
    if (display.code === 'VERSION_CONFLICT') {
      conflict.value = true
      statusText.value = '课程版本已变化，请重新加载最新资料后再提交。'
    } else {
      statusText.value = isCreate.value ? '课程创建失败，请根据提示重试。' : '课程保存失败，请根据提示重试。'
    }
  } finally {
    submitting.value = false
  }
}

async function handleSubmitReview(): Promise<void> {
  if (!detail.value || submittingReview.value) return
  submittingReview.value = true
  errorMessage.value = ''
  conflict.value = false
  statusText.value = '正在提交课程审核，请稍候……'
  try {
    const submitted = await submitCourse(detail.value.id, version.value, submitReviewKey.value)
    submitReviewKey.value = newIdempotencyKey()
    applyDetail(submitted, false)
    statusText.value = '课程已提交审核；审核完成前内容锁定，不可修改。'
  } catch (error) {
    if (isSessionLost(error)) {
      userStore.clearSession()
      await router.replace(loginLocation(route.fullPath))
      return
    }
    const display = describeManagementError(error)
    errorMessage.value = display.message
    if (display.code === 'VERSION_CONFLICT') {
      conflict.value = true
      statusText.value = '课程版本已变化，请重新加载最新资料后再提交。'
      submitReviewKey.value = newIdempotencyKey()
    } else if (display.code === 'INVALID_STATE_TRANSITION') {
      // 状态已被审核端或本人并发变更：重载最新资料；版本随之变化，需新幂等键。
      submitReviewKey.value = newIdempotencyKey()
      await loadCourse(false)
      statusText.value = '课程状态已变化，已加载最新资料。'
    } else {
      // 相同输入的失败重试复用同一幂等键（页面规划 §6.7 第 778 条）。
      statusText.value = '提交审核失败，请根据提示重试。'
    }
  } finally {
    submittingReview.value = false
  }
}

function goList(): void {
  void router.push('/lecturer/courses')
}

function goPreview(): void {
  if (detail.value) void router.push(`/lecturer/courses/${detail.value.id}/preview`)
}

watch(
  () => route.params.courseId,
  () => syncRoute(),
)

onMounted(async () => {
  courseId.value = typeof route.params.courseId === 'string' ? route.params.courseId : ''
  isCreate.value = courseId.value.length === 0
  canAssignLecturer.value = userStore.hasPermission(PERMISSIONS.courseManageAll)
  await loadCategories()
  if (!isCreate.value) await loadCourse()
  else statusText.value = '请填写课程基本信息。'
})
</script>

<template>
  <main class="page-stack course-edit-page">
    <header class="page-heading">
      <div class="page-heading-copy">
        <h1>{{ isCreate ? '创建课程' : '编辑课程' }}</h1>
        <p class="muted">维护课程基本信息、章节与视频；封面和学习辅助由异步 Worker 处理。</p>
      </div>
      <div class="page-actions">
        <el-button @click="goList">返回课程列表</el-button>
        <el-button v-if="detail?.capabilities.canPreview" plain @click="goPreview">预览课程</el-button>
        <el-button
          v-if="isCreate || detail?.capabilities.canEdit"
          type="primary"
          native-type="submit"
          form="course-basic-form"
          :loading="submitting"
          :disabled="submitting || loading"
        >
          {{ isCreate ? '创建课程' : '保存课程' }}
        </el-button>
      </div>
    </header>

    <p class="page-status" role="status" aria-live="polite">{{ statusText }}</p>
    <el-alert
      v-if="errorMessage"
      type="error"
      :closable="false"
      show-icon
      title="操作失败"
      :description="errorMessage"
    />
    <el-alert
      v-if="conflict"
      type="warning"
      :closable="false"
      show-icon
      title="版本冲突"
      description="当前草稿已保留。重新加载不会自动覆盖草稿，也不会自动重试保存。"
    >
      <el-button type="warning" plain :loading="loading" @click="loadCourse(true)">重新加载最新课程</el-button>
    </el-alert>

    <div v-if="loading && !detail && !isCreate" class="surface-panel skeleton-panel">
      <el-skeleton :rows="6" animated aria-label="正在加载课程资料" />
    </div>

    <template v-else-if="isCreate || detail">
      <section v-if="detail" class="course-identity surface-panel" aria-label="课程身份与状态">
        <div class="identity-main">
          <div class="identity-cover" aria-label="课程封面">
            <img v-if="detail.cover.url" :src="detail.cover.url" alt="" />
            <span v-else>暂无封面</span>
          </div>
          <div class="identity-copy">
            <div class="identity-title">
              <h2>{{ detail.title }}</h2>
              <el-tag
                class="status-tag"
                :class="`status-${detail.status.toLowerCase()}`"
                :type="statusTypes[detail.status]"
                size="small"
              >
                {{ statusLabels[detail.status] }}
              </el-tag>
              <el-tag :type="detail.sensitivity === 'SENSITIVE' ? 'warning' : 'info'" size="small">
                {{ detail.sensitivity === 'SENSITIVE' ? '敏感' : '普通' }}
              </el-tag>
            </div>
            <dl class="identity-facts">
              <div><dt>当前版本</dt><dd>{{ detail.version }}</dd></div>
              <div><dt>讲师</dt><dd>{{ detail.lecturer.displayName }}</dd></div>
              <div><dt>提交时间</dt><dd>{{ formatDateTime(detail.submittedAt) }}</dd></div>
            </dl>
          </div>
        </div>

        <div v-if="canSubmitReview" class="review-submit">
          <p>提交后课程进入待审核状态并锁定内容；驳回后可修改并重新提交。</p>
          <el-button type="primary" :loading="submittingReview" @click="handleSubmitReview">提交审核</el-button>
        </div>
        <div v-else-if="!detail.capabilities.canEdit" class="lock-note">
          <strong>内容已锁定</strong>
          <p>待审核、已发布或已下架课程的内容由服务端状态权限锁定。</p>
        </div>
      </section>

      <el-tabs v-if="detail" default-value="0" class="course-tabs">
        <el-tab-pane label="基本信息">
          <section class="surface-panel tab-panel basic-panel">
            <el-alert
              v-if="!detail.capabilities.canEdit"
              type="info"
              :closable="false"
              show-icon
              title="课程当前为只读状态"
              description="待审核、已发布或已下架课程的内容由服务端状态权限锁定。"
            />
            <div v-else>
              <div class="panel-heading">
                <div>
                  <h2>课程基本信息</h2>
                  <p>保存时携带当前课程版本，版本变化时会保留草稿并提示重新加载。</p>
                </div>
              </div>
              <CourseBasicForm
                id="course-basic-form"
                :model-value="form"
                :categories="categories"
                mode="edit"
                :version="version"
                :submitting="submitting"
                :allow-lecturer-assignment="canAssignLecturer"
                @update:model-value="updateForm"
                @submit="handleSubmit"
              />
            </div>
          </section>
        </el-tab-pane>

        <el-tab-pane label="章节与视频">
          <section class="surface-panel tab-panel chapter-panel">
            <ChapterVideoTab :course="detail" @changed="handleCurriculumChanged" />
          </section>
        </el-tab-pane>

        <el-tab-pane v-if="detail.capabilities.canManageQuiz" label="测验设置">
          <section class="surface-panel tab-panel quiz-panel">
            <QuizSettingsTab :course="detail" />
          </section>
        </el-tab-pane>
      </el-tabs>

      <section v-else class="surface-panel tab-panel basic-panel create-panel">
        <div class="panel-heading">
          <div>
            <h2>课程基本信息</h2>
            <p>创建草稿后，可继续维护章节、视频与测验设置。</p>
          </div>
        </div>
        <CourseBasicForm
          id="course-basic-form"
          :model-value="form"
          :categories="categories"
          mode="create"
          :version="version"
          :submitting="submitting"
          :allow-lecturer-assignment="canAssignLecturer"
          @update:model-value="updateForm"
          @submit="handleSubmit"
        />
      </section>
    </template>
  </main>
</template>

<style scoped>
.course-edit-page {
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

.skeleton-panel {
  min-width: 0;
  padding: 22px;
}

.course-identity {
  display: flex;
  min-width: 0;
  align-items: center;
  justify-content: space-between;
  gap: 24px;
  padding: 22px;
}

.identity-main {
  display: grid;
  min-width: 0;
  grid-template-columns: 128px minmax(0, 1fr);
  gap: 20px;
  align-items: center;
}

.identity-cover {
  display: grid;
  width: 132px;
  aspect-ratio: 16 / 9;
  place-items: center;
  overflow: hidden;
  border-radius: var(--elp-radius-md);
  background: linear-gradient(135deg, #e8efff, #f4f8ff);
  color: var(--elp-muted);
  font-size: 12px;
}

.identity-cover img {
  width: 100%;
  height: 100%;
  object-fit: cover;
}

.identity-copy {
  min-width: 0;
}

.identity-title {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 9px;
}

.identity-title h2 {
  margin: 0;
  overflow-wrap: anywhere;
  color: var(--elp-text);
  font-size: 16px;
  font-weight: 600;
  line-height: 1.5;
}

.status-draft,
.status-rejected {
  --el-tag-bg-color: var(--elp-primary-soft);
  --el-tag-border-color: transparent;
  --el-tag-text-color: var(--elp-primary-dark);
}

.status-pending_review {
  --el-tag-bg-color: color-mix(in srgb, var(--elp-warning) 12%, var(--elp-surface));
  --el-tag-border-color: transparent;
  --el-tag-text-color: var(--elp-warning);
}

.status-published {
  --el-tag-bg-color: color-mix(in srgb, var(--elp-success) 12%, var(--elp-surface));
  --el-tag-border-color: transparent;
  --el-tag-text-color: var(--elp-success);
}

.status-offline {
  --el-tag-bg-color: var(--elp-bg);
  --el-tag-border-color: transparent;
  --el-tag-text-color: var(--elp-muted);
}

.identity-facts {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: 12px 20px;
  margin: 16px 0 0;
}

.identity-facts div {
  min-width: 0;
}

.identity-facts dt {
  color: var(--elp-muted);
  font-size: 11px;
}

.identity-facts dd {
  margin: 5px 0 0;
  overflow-wrap: anywhere;
  color: var(--elp-text);
  font-size: 13px;
  font-weight: 600;
}

.review-submit,
.lock-note {
  flex: 0 1 310px;
  min-width: 0;
  padding: 15px;
  border-radius: 12px;
}

.review-submit {
  border: 1px solid color-mix(in srgb, var(--elp-primary) 18%, var(--elp-border));
  background: var(--elp-primary-soft);
}

.lock-note {
  border: 1px solid var(--elp-border);
  background: var(--elp-surface-soft);
}

.review-submit p,
.lock-note p {
  margin: 0 0 12px;
  color: var(--elp-muted);
  font-size: 12px;
  line-height: 1.65;
}

.lock-note strong {
  color: var(--elp-navy);
  font-size: 13px;
}

.lock-note p {
  margin: 5px 0 0;
}

.course-tabs :deep(.el-tabs__content) {
  padding-top: 18px;
}

.tab-panel {
  min-width: 0;
  padding: 22px;
}

.basic-panel :deep(.el-form) {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  column-gap: 24px;
}

.basic-panel :deep(.el-form-item) {
  min-width: 0;
}

.basic-panel :deep(.el-form-item:nth-child(3)),
.basic-panel :deep(.el-form-item:nth-child(4)),
.basic-panel :deep(.el-form-item:nth-child(5)),
.basic-panel :deep(.form-error) {
  grid-column: 1 / -1;
}

.basic-panel :deep(.el-form > .el-button) {
  justify-self: start;
}

.chapter-panel :deep(.chapter-tab) {
  gap: 16px;
}

.chapter-panel :deep(.heading h2) {
  color: var(--elp-navy);
  font-size: 18px;
}

.chapter-panel :deep(.muted),
.chapter-panel :deep(.status) {
  color: var(--elp-muted);
}

.chapter-panel :deep(.error) {
  color: var(--elp-danger);
}

.chapter-panel :deep(.notice) {
  padding: 12px 14px;
  border: 1px solid color-mix(in srgb, var(--elp-warning) 35%, var(--elp-border));
  border-radius: 12px;
  background: color-mix(in srgb, var(--elp-warning) 8%, var(--elp-surface));
  color: var(--elp-warning);
}

.chapter-panel :deep(.chapter-form) {
  gap: 10px 12px;
  padding: 16px;
  border: 1px solid var(--elp-border);
  border-radius: 14px;
  background: var(--elp-surface-soft);
}

.chapter-panel :deep(.chapter-form label) {
  color: var(--elp-text);
  font-size: 13px;
  font-weight: 600;
}

.chapter-panel :deep(.chapter-form input) {
  min-width: 0;
  border-color: var(--elp-border);
  border-radius: var(--elp-radius-sm);
  background: var(--elp-surface);
  color: var(--elp-text);
}

.chapter-panel :deep(.chapter) {
  gap: 14px;
  padding: 18px;
  border-color: var(--elp-border);
  border-radius: 14px;
  background: var(--elp-surface);
}

.chapter-panel :deep(.chapter-heading h3) {
  color: var(--elp-navy);
  font-size: 16px;
}

.chapter-panel :deep(.videos) {
  gap: 8px;
  padding: 0;
  list-style: none;
}

.chapter-panel :deep(.videos li) {
  flex-wrap: wrap;
  padding: 11px 12px;
  border: 1px solid var(--elp-border);
  border-radius: 10px;
  background: var(--elp-surface-soft);
  color: var(--elp-text);
  font-size: 13px;
}

.chapter-panel :deep(.primary),
.chapter-panel :deep(.danger) {
  border-radius: var(--elp-radius-sm);
}

.chapter-panel :deep(.primary) {
  background: var(--elp-primary);
  color: var(--elp-surface);
}

.chapter-panel :deep(.primary:hover:not(:disabled)) {
  background: var(--elp-primary-dark);
}

.chapter-panel :deep(.danger) {
  background: color-mix(in srgb, var(--elp-danger) 9%, var(--elp-surface));
  color: var(--elp-danger);
}

.chapter-panel :deep(.upload-panel) {
  border-color: var(--elp-border);
  border-radius: 12px;
  background: var(--elp-surface-soft);
}

.chapter-panel :deep(.upload-panel input:not([type='file'])) {
  border-color: var(--elp-border);
  border-radius: var(--elp-radius-sm);
  background: var(--elp-surface);
  color: var(--elp-text);
}

.chapter-panel :deep(.upload-panel .status),
.chapter-panel :deep(.upload-panel .hint),
.chapter-panel :deep(.upload-panel .quota) {
  color: var(--elp-muted);
}

.chapter-panel :deep(.upload-panel .error) {
  color: var(--elp-danger);
}

.chapter-panel :deep(.upload-panel .primary) {
  border-radius: var(--elp-radius-sm);
  background: var(--elp-primary);
  color: var(--elp-surface);
}

.quiz-panel :deep(.quiz-settings) {
  gap: 16px;
}

.quiz-panel :deep(.heading h2),
.quiz-panel :deep(.questions-heading h3),
.quiz-panel :deep(.question-heading h4) {
  color: var(--elp-navy);
}

.quiz-panel :deep(.muted),
.quiz-panel :deep(.status) {
  color: var(--elp-muted);
}

.quiz-panel :deep(.error) {
  color: var(--elp-danger);
}

.quiz-panel :deep(.config-form),
.quiz-panel :deep(.question-item) {
  border-color: var(--elp-border);
  border-radius: 14px;
  background: var(--elp-surface-soft);
}

.quiz-panel :deep(.config-form input[type='text']),
.quiz-panel :deep(.config-form textarea) {
  border-color: var(--elp-border);
  border-radius: var(--elp-radius-sm);
  background: var(--elp-surface);
  color: var(--elp-text);
}

@media (max-width: 1000px) {
  .course-identity {
    align-items: stretch;
    flex-direction: column;
  }

  .review-submit,
  .lock-note {
    flex-basis: auto;
  }
}

@media (max-width: 720px) {
  .page-heading {
    align-items: flex-start;
    flex-direction: column;
  }

  .page-actions {
    width: 100%;
  }

  .identity-main {
    grid-template-columns: 1fr;
  }

  .identity-cover {
    width: 100%;
  }

  .identity-facts {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }

  .basic-panel :deep(.el-form) {
    grid-template-columns: 1fr;
  }

  .basic-panel :deep(.el-form-item) {
    grid-column: 1 / -1;
  }

  .chapter-panel :deep(.chapter-form) {
    grid-template-columns: 1fr;
  }
}

@media (max-width: 480px) {
  .identity-facts {
    grid-template-columns: 1fr;
  }

  .skeleton-panel,
  .tab-panel,
  .course-identity {
    padding: 18px;
  }
}
</style>
