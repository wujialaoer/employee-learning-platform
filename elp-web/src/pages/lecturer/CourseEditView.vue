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
      const created = await createCourse(payload, idempotencyKey.value)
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
    <div class="page-heading">
      <div>
        <h1>{{ isCreate ? '创建课程' : '编辑课程' }}</h1>
        <p class="muted">维护课程基本信息、章节与视频；封面和学习辅助由异步 Worker 处理。</p>
      </div>
      <el-button @click="goList">返回课程列表</el-button>
    </div>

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

    <el-skeleton v-if="loading && !detail && !isCreate" :rows="6" animated />

    <template v-else-if="isCreate || detail">
      <el-descriptions v-if="detail" :column="2" border class="course-facts">
        <el-descriptions-item label="状态">{{ detail.status }}</el-descriptions-item>
        <el-descriptions-item label="当前版本">{{ detail.version }}</el-descriptions-item>
        <el-descriptions-item label="讲师">{{ detail.lecturer.displayName }}</el-descriptions-item>
        <el-descriptions-item label="提交时间">{{ formatDateTime(detail.submittedAt) }}</el-descriptions-item>
      </el-descriptions>

      <el-card v-if="canSubmitReview" class="form-card submit-review-card">
        <template #header>提交审核</template>
        <p class="muted">提交后课程进入待审核状态并锁定内容；驳回后可修改并重新提交。</p>
        <el-button type="primary" :loading="submittingReview" @click="handleSubmitReview">
          提交审核
        </el-button>
      </el-card>

      <el-tabs v-if="detail" model-value="basic">
        <el-tab-pane label="基本信息">
          <el-alert
            v-if="!detail.capabilities.canEdit"
            type="info"
            :closable="false"
            show-icon
            title="课程当前为只读状态"
            description="待审核、已发布或已下架课程的内容由服务端状态权限锁定。"
          />
          <el-card v-else class="form-card">
            <template #header>修改课程基本信息</template>
            <CourseBasicForm
              :model-value="form"
              :categories="categories"
              mode="edit"
              :version="version"
              :submitting="submitting"
              :allow-lecturer-assignment="canAssignLecturer"
              @update:model-value="updateForm"
              @submit="handleSubmit"
            />
          </el-card>
        </el-tab-pane>
        <el-tab-pane label="章节与视频">
          <ChapterVideoTab :course="detail" @changed="loadCourse(false)" />
        </el-tab-pane>
        <el-tab-pane v-if="detail.capabilities.canManageQuiz" label="测验设置">
          <QuizSettingsTab :course="detail" />
        </el-tab-pane>
      </el-tabs>

      <el-card v-else class="form-card">
        <template #header>课程基本信息</template>
        <CourseBasicForm
          :model-value="form"
          :categories="categories"
          mode="create"
          :version="version"
          :submitting="submitting"
          :allow-lecturer-assignment="canAssignLecturer"
          @update:model-value="updateForm"
          @submit="handleSubmit"
        />
      </el-card>

      <div v-if="detail?.capabilities.canPreview" class="actions">
        <el-button type="primary" plain @click="goPreview">预览课程</el-button>
      </div>
    </template>
  </main>
</template>

<style scoped>
.page-stack {
  display: grid;
  gap: 18px;
  max-width: 960px;
  margin: 0 auto;
  padding: 24px 18px;
}

.page-heading,
.actions {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 16px;
}

.page-heading h1 {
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

.course-facts {
  margin-bottom: 4px;
}

.form-card {
  min-width: 0;
}

.actions {
  justify-content: flex-start;
}
</style>
