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
const auditActionLabels: Record<string, string> = {
  ...actionLabels,
  EDIT: '下架编辑',
}
const statusLabels: Record<CoursePreviewData['status'], string> = {
  DRAFT: '草稿',
  PENDING_REVIEW: '待审核',
  PUBLISHED: '已发布',
  REJECTED: '已驳回',
  OFFLINE: '已下架',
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
    timeZone: 'Asia/Shanghai', year: 'numeric', month: '2-digit', day: '2-digit', hour: '2-digit', minute: '2-digit', hour12: false,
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
  <main class="page-stack audit-detail-page">
    <header class="page-heading">
      <div class="page-heading-copy">
        <h1>课程审核详情</h1>
        <p class="muted">预览不写入学习进度；学习辅助处理中或失败不影响课程审核。</p>
      </div>
      <div class="page-actions">
        <el-button @click="router.push('/admin/course-audits')">返回审核列表</el-button>
      </div>
    </header>

    <p class="page-status" role="status" aria-live="polite">{{ statusText }}</p>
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
    <el-skeleton v-if="loading && !preview" :rows="10" animated />

    <div v-else-if="preview" v-loading="loading" class="audit-content">
      <section class="surface-panel identity-panel" aria-labelledby="audit-identity-title">
        <div class="panel-heading">
          <div>
            <h2 id="audit-identity-title">审核身份与课程信息</h2>
            <p>当前状态：{{ statusLabels[preview.status] }} · 课程版本 {{ preview.version }}</p>
          </div>
          <span class="version-badge">版本 {{ preview.version }}</span>
        </div>
        <CoursePreviewHeader :preview="preview" />
      </section>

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

      <section class="table-panel" aria-labelledby="video-metadata-title">
        <div class="table-toolbar table-heading">
          <div>
            <h2 id="video-metadata-title">视频元数据</h2>
            <p>只读展示视频处理状态、时长、分辨率与文件大小。</p>
          </div>
        </div>
        <div class="table-scroll">
          <el-table :data="preview.videos" stripe>
          <el-table-column prop="title" label="视频" min-width="160" />
          <el-table-column prop="fileName" label="文件" min-width="160" />
          <el-table-column label="状态" width="120">
            <template #default="{ row }">
              <el-tag :type="row.status === 'READY' ? 'success' : row.status === 'FAILED' ? 'danger' : 'info'" size="small">
                {{ row.status }}
              </el-tag>
            </template>
          </el-table-column>
          <el-table-column label="时长 / 分辨率" min-width="150">
            <template #default="{ row }">
              {{ row.durationSec ?? '—' }} 秒 / {{ row.width ?? '—' }} × {{ row.height ?? '—' }}
            </template>
          </el-table-column>
          <el-table-column prop="sizeBytes" label="大小（字节）" min-width="130" />
        </el-table>
        </div>
      </section>

      <section class="table-panel" aria-labelledby="audit-records-title">
        <div class="table-toolbar table-heading">
          <div>
            <h2 id="audit-records-title">审核记录（只读）</h2>
            <p>审核与状态变更记录不可修改或删除。</p>
          </div>
        </div>
        <div v-if="preview.auditRecords.length === 0" class="page-empty table-empty">
          <strong>暂无审核记录</strong>
          <p>课程提交审核后，记录会显示在这里。</p>
        </div>
        <div v-else class="table-scroll">
          <el-table :data="preview.auditRecords" stripe>
          <el-table-column label="动作" width="120">
            <template #default="{ row }">{{ auditActionLabels[row.action] ?? row.action }}</template>
          </el-table-column>
          <el-table-column prop="operator.displayName" label="操作人" min-width="120" />
          <el-table-column label="状态变化" min-width="180">
            <template #default="{ row }">
              {{ row.fromStatus ? statusLabels[row.fromStatus] : '—' }} → {{ statusLabels[row.toStatus] }}
            </template>
          </el-table-column>
          <el-table-column prop="courseVersion" label="课程版本" width="100" />
          <el-table-column prop="reason" label="原因" min-width="200" show-overflow-tooltip />
          <el-table-column label="时间" min-width="170">
            <template #default="{ row }">{{ formatTime(row.createdAt) }}</template>
          </el-table-column>
        </el-table>
        </div>
      </section>

      <section class="surface-panel action-card" aria-labelledby="audit-actions-title">
        <div class="panel-heading">
          <div>
            <h2 id="audit-actions-title">审核操作</h2>
            <p>所有操作均为高风险操作，会在提交时按当前版本再次校验。</p>
          </div>
        </div>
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
      </section>
    </div>

    <el-dialog
      v-if="action"
      :model-value="true"
      :title="`确认${actionLabels[action]}`"
      width="min(560px, calc(100vw - 32px))"
      :close-on-click-modal="false"
      :close-on-press-escape="!submitting"
      :show-close="!submitting"
      @close="closeAction"
    >
      <el-form label-position="top" @submit.prevent="submitAction">
        <p class="dialog-course">课程：{{ preview?.title }}；当前版本：{{ preview?.version }}。</p>
        <el-form-item v-if="action !== 'APPROVE' && action !== 'SUBMIT'" label="原因（驳回必填）">
          <el-input
            v-model="actionReason"
            type="textarea"
            :rows="3"
            maxlength="1000"
            show-word-limit
            :disabled="submitting"
          />
        </el-form-item>
        <el-checkbox v-model="confirmed" :disabled="submitting">我已核对课程内容，并确认执行本次操作。</el-checkbox>
        <p v-if="actionError" class="error" role="alert">{{ actionError }}</p>
      </el-form>
      <template #footer>
        <el-button :disabled="submitting" @click="closeAction">取消</el-button>
        <el-button
          :type="action === 'REJECT' || action === 'OFFLINE' ? 'danger' : 'primary'"
          :loading="submitting"
          :disabled="submitting"
          @click="submitAction"
        >
          确认{{ actionLabels[action] }}
        </el-button>
      </template>
    </el-dialog>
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

.audit-content {
  display: grid;
  grid-template-columns: minmax(0, 1fr) 340px;
  align-items: start;
  gap: 16px;
  min-width: 0;
}

.audit-content > :not(.action-card) {
  grid-column: 1;
}

.audit-content > .action-card {
  position: sticky;
  top: calc(var(--elp-header-height) + var(--elp-crumb-height) + 16px);
  grid-column: 2;
  grid-row: 1 / span 4;
}

.identity-panel,
.action-card {
  min-width: 0;
  overflow: hidden;
}

.identity-panel :deep(.preview-header) {
  padding: 16px 20px;
  border: 0;
}

.version-badge {
  flex: 0 0 auto;
  padding: 2px 6px;
  border-radius: 4px;
  background: var(--elp-neutral-soft);
  color: var(--elp-text-secondary);
  font-size: 11px;
  font-weight: 400;
}

.preview-grid {
  display: grid;
  grid-template-columns: minmax(260px, 0.8fr) minmax(0, 2fr);
  gap: 16px;
  min-width: 0;
}

.preview-grid :deep(.directory h2),
.preview-grid :deep(.player h2) {
  position: absolute;
  width: 1px;
  height: 1px;
  padding: 0;
  margin: -1px;
  overflow: hidden;
  clip: rect(0, 0, 0, 0);
  white-space: nowrap;
  border: 0;
}

.preview-grid :deep(.el-card__body) {
  padding: 16px 20px;
}

.table-heading {
  align-items: center;
}

.table-heading h2 {
  margin: 0;
  color: var(--elp-text);
  font-size: 15px;
  font-weight: 600;
}

.table-heading p {
  margin: 6px 0 0;
  color: var(--elp-muted);
  font-size: 12px;
  line-height: 1.6;
}

.table-empty {
  border: 0;
  border-radius: 0;
  box-shadow: none;
}

.table-scroll {
  width: 100%;
  min-width: 0;
  overflow-x: auto;
}

.metadata {
  display: flex;
  flex-wrap: wrap;
  gap: 6px 16px;
  padding: 16px 20px 0;
  color: var(--elp-muted);
  font-size: 12px;
}

.actions {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 10px;
  padding: 14px 20px 18px;
}

.dialog-course {
  margin: 0 0 18px;
  color: var(--elp-muted);
  line-height: 1.7;
}

.error {
  margin: 14px 0 0;
  color: var(--elp-danger);
  font-size: 13px;
}

.validation-list {
  margin: 8px 0 0;
  padding-left: 20px;
}

@media (max-width: 1020px) {
  .audit-content {
    grid-template-columns: minmax(0, 1fr);
  }

  .audit-content > :not(.action-card),
  .audit-content > .action-card {
    position: static;
    grid-column: 1;
    grid-row: auto;
  }
}

@media (max-width: 860px) {
  .preview-grid {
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

  .panel-heading {
    align-items: flex-start;
    flex-direction: column;
  }
}
</style>
