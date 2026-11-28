<script setup lang="ts">
import { computed, onMounted, reactive, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'

import { decideCourseAudit, getCourseAudit, submitOfflineCourse } from '@/api/admin/course-audit'
import { changeCourseStatus } from '@/api/admin/course-status'
import { ApiError } from '@/api/client'
import { loginLocation } from '@/api/auth/redirect'
import { isSessionLost } from '@/api/auth/auth'
import { newIdempotencyKey } from '@/api/management/courses'
import type { CoursePreviewData } from '@/api/management/preview'
import CoursePreviewDirectory from '@/components/course/CoursePreviewDirectory.vue'
import CoursePreviewHeader from '@/components/course/CoursePreviewHeader.vue'
import CoursePreviewPlayer from '@/components/course/CoursePreviewPlayer.vue'
import { useUserStore } from '@/stores/user'

type AuditAction = 'APPROVE' | 'REJECT' | 'OFFLINE' | 'REPUBLISH' | 'SUBMIT'

const route = useRoute()
const router = useRouter()
const userStore = useUserStore()
const courseId = ref('')
const preview = ref<CoursePreviewData | null>(null)
const selectedVideoId = ref('')
const loading = ref(false)
const submitting = ref(false)
const errorMessage = ref('')
const statusText = ref('正在加载审核详情……')
const action = ref<AuditAction | null>(null)
const actionKey = ref('')
const actionReason = ref('')
const confirmed = ref(false)
const actionError = ref('')
const validationErrors = ref<Array<{ field?: string; message: string }>>([])

const selectedVideo = computed(
  () => preview.value?.videos.find((video) => video.id === selectedVideoId.value) ?? null,
)
const canRepublish = computed(() => {
  const current = preview.value
  if (!current || current.status !== 'OFFLINE') return false
  const approved = current.auditRecords.some(
    (record) => record.action === 'APPROVE' && record.courseVersion === current.version,
  )
  const editedAfterApproval = current.auditRecords.some(
    (record) => record.action === 'EDIT' && record.courseVersion >= current.version,
  )
  return approved && !editedAfterApproval
})
const canResubmit = computed(
  () => preview.value?.status === 'OFFLINE' && !canRepublish.value,
)
const actionLabels: Record<AuditAction, string> = {
  APPROVE: '审核通过',
  REJECT: '驳回课程',
  OFFLINE: '下架课程',
  REPUBLISH: '重新上架',
  SUBMIT: '重新提交审核',
}

function newKey(): string {
  return newIdempotencyKey()
}

function selectInitialVideo(data: CoursePreviewData): void {
  selectedVideoId.value =
    data.videos.find((video) => video.enabled && video.status === 'READY')?.id ??
    data.videos.find((video) => video.enabled)?.id ??
    ''
}

async function loadPreview(preserveFeedback = false): Promise<void> {
  if (!courseId.value || loading.value) return
  loading.value = true
  if (!preserveFeedback) {
    errorMessage.value = ''
    validationErrors.value = []
    statusText.value = '正在加载审核详情……'
  }
  try {
    const data = await getCourseAudit(courseId.value)
    preview.value = data
    selectInitialVideo(data)
    if (!preserveFeedback) statusText.value = '审核详情已加载；操作会按当前版本再次校验。'
  } catch (error) {
    if (isSessionLost(error)) {
      userStore.clearSession()
      await router.replace(loginLocation(`/admin/courses/${courseId.value}/audit`))
      return
    }
    if (error instanceof ApiError && error.code === 'COURSE_NOT_FOUND') {
      await router.replace('/404')
      return
    }
    if (error instanceof ApiError && error.code === 'FORBIDDEN') {
      await router.replace('/403')
      return
    }
    errorMessage.value = error instanceof Error ? error.message : '审核详情加载失败'
    statusText.value = '审核详情加载失败，请重试。'
  } finally {
    loading.value = false
  }
}

function openAction(value: AuditAction): void {
  action.value = value
  actionKey.value = newKey()
  actionReason.value = ''
  confirmed.value = false
  actionError.value = ''
  validationErrors.value = []
}

function closeAction(): void {
  if (submitting.value) return
  action.value = null
  actionError.value = ''
  validationErrors.value = []
}

async function submitAction(): Promise<void> {
  const current = preview.value
  const selectedAction = action.value
  if (!current || !selectedAction || submitting.value) return
  if (!confirmed.value) {
    actionError.value = '请确认本次高风险操作。'
    return
  }
  const reason = actionReason.value.trim()
  if (selectedAction === 'REJECT' && !reason) {
    actionError.value = '请填写驳回原因。'
    return
  }
  submitting.value = true
  actionError.value = ''
  validationErrors.value = []
  statusText.value = `正在${actionLabels[selectedAction]}……`
  try {
    if (selectedAction === 'SUBMIT') {
      await submitOfflineCourse(current.id, current.version, actionKey.value)
    } else if (selectedAction === 'OFFLINE' || selectedAction === 'REPUBLISH') {
      await changeCourseStatus(
        current.id,
        { action: selectedAction, reason, version: current.version },
        actionKey.value,
      )
    } else {
      await decideCourseAudit(
        current.id,
        { action: selectedAction, reason, version: current.version },
        actionKey.value,
      )
    }
    action.value = null
    statusText.value = `${actionLabels[selectedAction]}已生效。`
    await loadPreview(true)
  } catch (error) {
    action.value = null
    if (isSessionLost(error)) {
      userStore.clearSession()
      await router.replace(loginLocation(`/admin/courses/${courseId.value}/audit`))
      return
    }
    if (error instanceof ApiError) {
      if (error.code === 'COURSE_NOT_READY') {
        validationErrors.value = error.errors?.length
          ? error.errors
          : [{ message: '课程当前不满足发布条件，请检查章节、视频元数据和封面。' }]
        statusText.value = '课程未就绪，未执行审核通过。'
      } else if (error.code === 'VERSION_CONFLICT') {
        statusText.value = '课程版本已变化，已刷新详情，请重新确认。'
      } else if (error.code === 'INVALID_STATE_TRANSITION') {
        statusText.value = '课程状态已变化，已刷新详情，未自动重试。'
      } else {
        errorMessage.value = error.message
        statusText.value = '操作失败，请重试。'
      }
    } else {
      errorMessage.value = error instanceof Error ? error.message : '操作失败'
      statusText.value = '操作失败，请重试。'
    }
    await loadPreview(true)
  } finally {
    submitting.value = false
  }
}

function formatTime(value: string | null): string {
  if (!value) return '—'
  const date = new Date(value)
  if (Number.isNaN(date.getTime())) return value
  return new Intl.DateTimeFormat('zh-CN', {
    timeZone: 'Asia/Shanghai',
    year: 'numeric', month: '2-digit', day: '2-digit', hour: '2-digit', minute: '2-digit', hour12: false,
  }).format(date)
}

watch(
  () => route.params.courseId,
  () => {
    courseId.value = typeof route.params.courseId === 'string' ? route.params.courseId : ''
    preview.value = null
    selectedVideoId.value = ''
    action.value = null
    void loadPreview()
  },
)
onMounted(() => {
  courseId.value = typeof route.params.courseId === 'string' ? route.params.courseId : ''
  void loadPreview()
})
</script>

<template>
  <main class="page-stack">
    <div class="page-heading">
      <div>
        <h1>课程审核详情</h1>
        <p class="muted">预览不写入学习进度；学习辅助处理中或失败不影响课程审核。</p>
      </div>
      <el-button @click="router.push('/admin/course-audits')">返回审核列表</el-button>
    </div>

    <p class="status" role="status" aria-live="polite">{{ statusText }}</p>
    <el-alert v-if="errorMessage" type="error" :closable="false" show-icon title="操作或加载失败" :description="errorMessage" />
    <el-alert
      v-if="validationErrors.length"
      type="warning"
      :closable="false"
      show-icon
      title="COURSE_NOT_READY：课程尚未满足发布条件"
    >
      <ul class="validation-list">
        <li v-for="(issue, index) in validationErrors" :key="`${issue.field}-${index}`">
          <span v-if="issue.field">{{ issue.field }}：</span>{{ issue.message }}
        </li>
      </ul>
    </el-alert>
    <el-skeleton v-if="loading && !preview" :rows="8" animated />

    <template v-else-if="preview">
      <el-card><CoursePreviewHeader :preview="preview" /></el-card>

      <el-card class="action-card">
        <template #header>审核操作</template>
        <div class="metadata">
          <span>当前版本：{{ preview.version }}</span>
          <span>提交时间：{{ formatTime(preview.submittedAt) }}</span>
          <span>审核时间：{{ formatTime(preview.reviewedAt) }}</span>
        </div>
        <div class="actions">
          <el-button v-if="preview.status === 'PENDING_REVIEW'" type="success" :disabled="submitting" @click="openAction('APPROVE')">审核通过</el-button>
          <el-button v-if="preview.status === 'PENDING_REVIEW'" type="danger" :disabled="submitting" @click="openAction('REJECT')">驳回课程</el-button>
          <el-button v-if="preview.status === 'PUBLISHED'" type="danger" :disabled="submitting" @click="openAction('OFFLINE')">下架课程</el-button>
          <el-button v-if="canRepublish" type="success" :disabled="submitting" @click="openAction('REPUBLISH')">重新上架</el-button>
          <el-button v-if="canResubmit" type="primary" :disabled="submitting" @click="openAction('SUBMIT')">重新提交审核</el-button>
          <span v-if="preview.status === 'OFFLINE' && !canRepublish && !canResubmit" class="muted">当前状态不允许操作。</span>
        </div>
      </el-card>

      <div class="preview-grid">
        <el-card>
          <template #header>章节目录</template>
          <CoursePreviewDirectory
            :chapters="preview.chapters"
            :videos="preview.videos"
            :selected-video-id="selectedVideoId"
            @select="selectedVideoId = $event"
          />
        </el-card>
        <el-card>
          <template #header>视频预览</template>
          <CoursePreviewPlayer :course-id="preview.id" :video="selectedVideo" />
        </el-card>
      </div>

      <el-card>
        <template #header>视频元数据</template>
        <el-table :data="preview.videos" stripe>
          <el-table-column prop="title" label="视频" min-width="160" />
          <el-table-column prop="fileName" label="文件" min-width="160" />
          <el-table-column prop="status" label="状态" width="120" />
          <el-table-column label="时长 / 分辨率" min-width="150">
            <template #default="{ row }">
              {{ row.durationSec ?? '—' }} 秒 / {{ row.width ?? '—' }} × {{ row.height ?? '—' }}
            </template>
          </el-table-column>
          <el-table-column prop="sizeBytes" label="大小（字节）" min-width="130" />
        </el-table>
      </el-card>

      <el-card>
        <template #header>审核记录（只读）</template>
        <el-empty v-if="preview.auditRecords.length === 0" description="暂无审核记录" />
        <el-table v-else :data="preview.auditRecords" stripe>
          <el-table-column prop="action" label="动作" width="120" />
          <el-table-column prop="operator.displayName" label="操作人" min-width="120" />
          <el-table-column label="状态变化" min-width="180">
            <template #default="{ row }">{{ row.fromStatus ?? '—' }} → {{ row.toStatus }}</template>
          </el-table-column>
          <el-table-column prop="courseVersion" label="课程版本" width="100" />
          <el-table-column prop="reason" label="原因" min-width="200" show-overflow-tooltip />
          <el-table-column label="时间" min-width="170">
            <template #default="{ row }">{{ formatTime(row.createdAt) }}</template>
          </el-table-column>
        </el-table>
      </el-card>
    </template>

    <div v-if="action" class="dialog-backdrop">
      <section class="confirm-dialog" role="dialog" aria-modal="true" aria-labelledby="audit-action-title">
        <h2 id="audit-action-title">确认{{ actionLabels[action] }}</h2>
        <p>课程：{{ preview?.title }}；当前版本：{{ preview?.version }}。</p>
        <el-form label-position="top">
          <el-form-item v-if="action !== 'APPROVE' && action !== 'SUBMIT'" label="原因（驳回必填）">
            <el-input v-model="actionReason" type="textarea" :rows="3" maxlength="1000" show-word-limit />
          </el-form-item>
          <el-checkbox v-model="confirmed">我已核对课程内容，并确认执行本次操作。</el-checkbox>
        </el-form>
        <p v-if="actionError" class="error" role="alert">{{ actionError }}</p>
        <div class="dialog-actions">
          <el-button :disabled="submitting" @click="closeAction">取消</el-button>
          <el-button :type="action === 'REJECT' || action === 'OFFLINE' ? 'danger' : 'primary'" :loading="submitting" @click="submitAction">
            确认{{ actionLabels[action] }}
          </el-button>
        </div>
      </section>
    </div>
  </main>
</template>

<style scoped>
.page-stack { display: grid; gap: 18px; max-width: 1360px; margin: 0 auto; padding: 24px 18px; }
.page-heading, .actions, .dialog-actions { display: flex; flex-wrap: wrap; align-items: center; gap: 12px; }
.page-heading { justify-content: space-between; }
.page-heading h1 { margin: 0; }
.muted, .status { margin: 0; color: #6b7280; font-size: 13px; }
.metadata { display: flex; flex-wrap: wrap; gap: 18px; margin-bottom: 16px; }
.preview-grid { display: grid; grid-template-columns: minmax(260px, 0.8fr) minmax(0, 2fr); gap: 18px; }
.validation-list { margin: 8px 0 0; padding-left: 20px; }
.dialog-backdrop { position: fixed; inset: 0; z-index: 2000; display: grid; place-items: center; padding: 20px; background: rgb(0 0 0 / 35%); }
.confirm-dialog { width: min(560px, 100%); padding: 22px; border-radius: 10px; background: #fff; }
.confirm-dialog h2 { margin-top: 0; }
.dialog-actions { justify-content: flex-end; margin-top: 18px; }
.error { color: #b91c1c; }
@media (max-width: 860px) { .preview-grid { grid-template-columns: 1fr; } }
</style>
