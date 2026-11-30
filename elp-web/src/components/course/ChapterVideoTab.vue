<script setup lang="ts">
import { computed, reactive, ref, watch } from 'vue'

import { ApiError, apiClient } from '@/api/client'
import { describeManagementError } from '@/api/management/courses'
import type { CourseChapterItem, CourseDetailData, CourseVideoItem } from '@/api/management/types'
import type { ApiEnvelope } from '@/api/types'
import { createChapter, deleteChapter, deleteVideo } from '@/api/media/upload'
import type { ChapterWriteData, CurriculumDeleteData } from '@/api/media/types'
import VideoProcessingStatus from '@/components/course/VideoProcessingStatus.vue'
import VideoUploadPanel from '@/components/course/VideoUploadPanel.vue'

interface EditableFields {
  title: string
  sortOrder: number
  enabled: boolean
}

interface VideoWriteData {
  video: CourseVideoItem
  courseVersion: number
}

interface ChapterUpdatePayload {
  title: string
  sortOrder: number
  enabled?: boolean
  version: number
}

interface VideoUpdatePayload {
  title: string
  sortOrder: number
  enabled?: boolean
  version: number
}

const props = defineProps<{
  course: CourseDetailData
}>()

const emit = defineEmits<{
  changed: [courseVersion?: number]
}>()

const chapterForm = reactive({ title: '', sortOrder: 1 })
const chapterDrafts = reactive<Record<string, EditableFields>>({})
const videoDrafts = reactive<Record<string, EditableFields>>({})
const busy = ref(false)
const errorMessage = ref('')
const statusText = ref('')
const structureLocked = ref(false)
const canEdit = computed(() => props.course.capabilities.canEdit)
const structureEditable = computed(() => canEdit.value && !structureLocked.value)

function unwrapData<T>(envelope: ApiEnvelope<T> | undefined): T {
  const data = envelope?.data
  if (data === undefined || data === null) {
    throw new ApiError('服务端响应缺少数据字段', 'INVALID_RESPONSE')
  }
  return data
}

async function patchChapter(
  courseId: string,
  chapterId: string,
  payload: ChapterUpdatePayload,
): Promise<ChapterWriteData> {
  const response = await apiClient.patch<ApiEnvelope<ChapterWriteData>>(
    `/management/courses/${courseId}/chapters/${chapterId}`,
    payload,
  )
  return unwrapData(response.data)
}

async function patchVideo(
  courseId: string,
  videoId: string,
  payload: VideoUpdatePayload,
): Promise<VideoWriteData> {
  const response = await apiClient.patch<ApiEnvelope<VideoWriteData>>(
    `/management/courses/${courseId}/videos/${videoId}`,
    payload,
  )
  return unwrapData(response.data)
}

function syncDrafts(): void {
  for (const chapter of props.course.chapters) {
    chapterDrafts[chapter.id] = {
      title: chapter.title,
      sortOrder: chapter.sortOrder,
      enabled: chapter.enabled,
    }
  }
  for (const video of props.course.videos) {
    videoDrafts[video.id] = {
      title: video.title,
      sortOrder: video.sortOrder,
      enabled: video.enabled,
    }
  }
}

watch(() => props.course.id, () => {
  structureLocked.value = false
  errorMessage.value = ''
  statusText.value = ''
})

watch(
  () => [props.course.chapters, props.course.videos],
  syncDrafts,
  { immediate: true, deep: true },
)

function setChapterEnabled(chapterId: string, value: boolean | string | number): void {
  const draft = chapterDrafts[chapterId]
  if (draft) draft.enabled = Boolean(value)
}

function setVideoEnabled(videoId: string, value: boolean | string | number): void {
  const draft = videoDrafts[videoId]
  if (draft) draft.enabled = Boolean(value)
}

function validDraft(draft: EditableFields | undefined): draft is EditableFields {
  return Boolean(draft?.title.trim()) && Number.isInteger(draft?.sortOrder) && (draft?.sortOrder ?? -1) >= 0
}

function showMutationError(error: unknown, draft?: EditableFields, sourceEnabled?: boolean): void {
  const display = describeManagementError(error)
  errorMessage.value = display.message
  if (display.code === 'COURSE_HAS_LEARNING_HISTORY') {
    structureLocked.value = true
    if (draft && sourceEnabled !== undefined) draft.enabled = sourceEnabled
    errorMessage.value = '课程已有学习记录，结构已冻结；标题和排序仍可调整。'
    statusText.value = '课程已有学习记录，不能新增、删除或修改启停状态。'
  }
}

async function addChapter(): Promise<void> {
  if (busy.value || !structureEditable || !chapterForm.title.trim()) return
  busy.value = true
  errorMessage.value = ''
  try {
    const result = await createChapter(props.course.id, {
      title: chapterForm.title.trim(),
      sortOrder: chapterForm.sortOrder,
      enabled: true,
    })
    chapterForm.title = ''
    chapterForm.sortOrder += 1
    statusText.value = '章节已创建。'
    emit('changed', result.courseVersion)
  } catch (error) {
    showMutationError(error)
    if (describeManagementError(error).code !== 'COURSE_HAS_LEARNING_HISTORY') {
      statusText.value = '章节创建失败，请根据提示重试。'
    }
  } finally {
    busy.value = false
  }
}

async function saveChapter(chapter: CourseChapterItem): Promise<void> {
  const draft = chapterDrafts[chapter.id]
  if (busy.value || !canEdit.value || !validDraft(draft)) {
    if (canEdit.value && !validDraft(draft)) errorMessage.value = '请输入章节标题和有效的排序值。'
    return
  }
  busy.value = true
  errorMessage.value = ''
  try {
    const payload: ChapterUpdatePayload = {
      title: draft.title.trim(),
      sortOrder: draft.sortOrder,
      version: chapter.version,
    }
    if (!structureLocked.value) payload.enabled = draft.enabled
    const result = await patchChapter(props.course.id, chapter.id, payload)
    statusText.value = '章节已保存。'
    emit('changed', result.courseVersion)
  } catch (error) {
    showMutationError(error, draft, chapter.enabled)
    if (describeManagementError(error).code !== 'COURSE_HAS_LEARNING_HISTORY') {
      statusText.value = '章节保存失败，请根据提示重试。'
    }
  } finally {
    busy.value = false
  }
}

async function removeChapter(chapterId: string): Promise<void> {
  if (busy.value || !structureEditable.value) return
  if (!window.confirm('删除章节会同时删除其下视频并清理关联任务，确认继续？')) return
  busy.value = true
  errorMessage.value = ''
  try {
    const result = await deleteChapter(props.course.id, chapterId)
    statusText.value = '章节已删除。'
    emit('changed', result.courseVersion)
  } catch (error) {
    showMutationError(error)
    if (describeManagementError(error).code !== 'COURSE_HAS_LEARNING_HISTORY') {
      statusText.value = '章节删除失败，请根据提示重试。'
    }
  } finally {
    busy.value = false
  }
}

async function saveVideo(video: CourseVideoItem): Promise<void> {
  const draft = videoDrafts[video.id]
  if (busy.value || !canEdit.value || !validDraft(draft)) {
    if (canEdit.value && !validDraft(draft)) errorMessage.value = '请输入视频标题和有效的排序值。'
    return
  }
  busy.value = true
  errorMessage.value = ''
  try {
    const payload: VideoUpdatePayload = {
      title: draft.title.trim(),
      sortOrder: draft.sortOrder,
      version: video.version,
    }
    if (!structureLocked.value) payload.enabled = draft.enabled
    const result = await patchVideo(props.course.id, video.id, payload)
    statusText.value = '视频已保存。'
    emit('changed', result.courseVersion)
  } catch (error) {
    showMutationError(error, draft, video.enabled)
    if (describeManagementError(error).code !== 'COURSE_HAS_LEARNING_HISTORY') {
      statusText.value = '视频保存失败，请根据提示重试。'
    }
  } finally {
    busy.value = false
  }
}

async function removeVideo(videoId: string): Promise<void> {
  if (busy.value || !structureEditable.value) return
  if (!window.confirm('删除视频会取消关联任务并释放配额，确认继续？')) return
  busy.value = true
  errorMessage.value = ''
  try {
    const result = await deleteVideo(props.course.id, videoId)
    statusText.value = '视频已删除。'
    emit('changed', result.courseVersion)
  } catch (error) {
    showMutationError(error)
    if (describeManagementError(error).code !== 'COURSE_HAS_LEARNING_HISTORY') {
      statusText.value = '视频删除失败，请根据提示重试。'
    }
  } finally {
    busy.value = false
  }
}
</script>

<template>
  <section class="chapter-tab" aria-labelledby="chapter-tab-title">
    <div class="heading">
      <h2 id="chapter-tab-title">章节与视频</h2>
      <span class="muted">父课程版本：{{ course.version }}</span>
    </div>

    <p class="status" role="status" aria-live="polite">{{ statusText }}</p>
    <p v-if="errorMessage" class="error" role="alert" aria-live="assertive">{{ errorMessage }}</p>
    <div v-if="!canEdit || structureLocked" class="notice" role="note">
      <template v-if="!canEdit">当前课程内容只读。</template>
      <template v-else>课程已有学习记录，结构已冻结；不能新增、删除章节/视频或修改启停状态，标题和排序仍可调整。</template>
    </div>

    <form v-if="structureEditable" class="chapter-form" @submit.prevent="addChapter">
      <div class="chapter-field chapter-field--title">
        <label for="chapter-title">新章节标题</label>
        <el-input id="chapter-title" v-model="chapterForm.title" name="chapterTitle" maxlength="100" placeholder="请输入章节标题" :disabled="busy" />
      </div>
      <div class="chapter-field chapter-field--sort">
        <label for="chapter-sort">排序</label>
        <el-input-number id="chapter-sort" v-model="chapterForm.sortOrder" name="chapterSort" :min="0" :disabled="busy" controls-position="right" />
      </div>
      <el-button class="primary" type="primary" native-type="submit" :loading="busy" :disabled="busy || !chapterForm.title.trim()">添加章节</el-button>
    </form>

    <article v-for="(chapter, index) in course.chapters" :key="chapter.id" class="chapter">
      <div class="chapter-heading">
        <div class="chapter-title">
          <span class="chapter-index" aria-hidden="true">{{ String(index + 1).padStart(2, '0') }}</span>
          <h3>{{ chapter.title }}</h3>
          <el-tag v-if="!chapter.enabled" type="info" size="small">已停用</el-tag>
        </div>
        <el-button v-if="structureEditable" type="danger" link :disabled="busy" @click="removeChapter(chapter.id)">删除章节</el-button>
      </div>

      <form v-if="canEdit" class="inline-edit-form chapter-edit-form" @submit.prevent="saveChapter(chapter)">
        <div class="inline-field inline-field--title">
          <label :for="`chapter-title-${chapter.id}`">章节标题</label>
          <el-input
            :id="`chapter-title-${chapter.id}`"
            v-model="chapterDrafts[chapter.id].title"
            :name="`chapterTitle-${chapter.id}`"
            maxlength="100"
            :disabled="busy"
          />
        </div>
        <div class="inline-field inline-field--sort">
          <label :for="`chapter-sort-${chapter.id}`">排序</label>
          <el-input-number
            :id="`chapter-sort-${chapter.id}`"
            v-model="chapterDrafts[chapter.id].sortOrder"
            :name="`chapterSort-${chapter.id}`"
            :min="0"
            :disabled="busy"
            controls-position="right"
          />
        </div>
        <el-switch
          class="enabled-switch"
          :model-value="chapterDrafts[chapter.id].enabled"
          :disabled="busy || structureLocked"
          :aria-label="`启用章节 ${chapter.title}`"
          @update:model-value="setChapterEnabled(chapter.id, $event)"
        />
        <el-button type="primary" native-type="submit" :loading="busy" :disabled="busy">保存章节</el-button>
      </form>

      <ul class="videos">
        <li v-for="video in course.videos.filter((item) => item.chapterId === chapter.id)" :key="video.id">
          <div class="video-row">
            <div class="video-copy">
              <strong>{{ video.title }}</strong>
              <span>{{ video.status }} · {{ video.enabled ? '启用' : '停用' }}</span>
            </div>
            <VideoProcessingStatus :course-id="course.id" :video-id="video.id" />
            <el-button v-if="structureEditable" type="danger" link :disabled="busy" @click="removeVideo(video.id)">删除视频</el-button>
          </div>
          <form v-if="canEdit" class="inline-edit-form video-edit-form" @submit.prevent="saveVideo(video)">
            <div class="inline-field inline-field--title">
              <label :for="`video-title-${video.id}`">视频标题</label>
              <el-input
                :id="`video-title-${video.id}`"
                v-model="videoDrafts[video.id].title"
                :name="`videoTitle-${video.id}`"
                maxlength="100"
                :disabled="busy"
              />
            </div>
            <div class="inline-field inline-field--sort">
              <label :for="`video-sort-${video.id}`">排序</label>
              <el-input-number
                :id="`video-sort-${video.id}`"
                v-model="videoDrafts[video.id].sortOrder"
                :name="`videoSort-${video.id}`"
                :min="0"
                :disabled="busy"
                controls-position="right"
              />
            </div>
            <el-switch
              class="enabled-switch"
              :model-value="videoDrafts[video.id].enabled"
              :disabled="busy || structureLocked"
              :aria-label="`启用视频 ${video.title}`"
              @update:model-value="setVideoEnabled(video.id, $event)"
            />
            <el-button type="primary" native-type="submit" :loading="busy" :disabled="busy">保存视频</el-button>
          </form>
        </li>
        <li v-if="course.videos.filter((item) => item.chapterId === chapter.id).length === 0" class="video-empty">
          暂无视频
        </li>
      </ul>
      <VideoUploadPanel
        v-if="structureEditable && chapter.enabled"
        :course-id="course.id"
        :chapter-id="chapter.id"
        :disabled="busy"
        @complete="emit('changed', undefined)"
      />
    </article>
  </section>
</template>

<style scoped>
.chapter-tab {
  display: grid;
  gap: 18px;
}

.heading,
.chapter-heading {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
}

.heading h2,
.chapter-heading h3 {
  margin: 0;
}

.heading h2 {
  color: var(--elp-navy, #101d3f);
  font-size: 19px;
}

.muted,
.status {
  margin: 0;
  color: var(--elp-muted, #64748b);
  font-size: 12px;
}

.error,
.notice {
  margin: 0;
  font-size: 13px;
  line-height: 1.65;
}

.error {
  padding: 10px 12px;
  border: 1px solid #fecaca;
  border-radius: 10px;
  background: #fef2f2;
  color: #b91c1c;
}

.notice {
  padding: 12px 14px;
  border: 1px solid #fde68a;
  border-radius: 11px;
  background: #fffbeb;
  color: #92400e;
}

.chapter-form {
  display: grid;
  grid-template-columns: minmax(0, 1fr) 130px auto;
  align-items: end;
  gap: 12px;
  padding: 16px;
  border: 1px solid var(--elp-border, #e5eaf2);
  border-radius: 14px;
  background: var(--elp-surface-soft, #f8fafc);
}

.chapter-field {
  display: grid;
  gap: 7px;
}

.chapter-field label {
  color: #334155;
  font-size: 12px;
  font-weight: 600;
}

.primary {
  border-radius: 10px;
}

.chapter {
  display: grid;
  gap: 14px;
  padding: 18px;
  border: 1px solid var(--elp-border, #e5eaf2);
  border-radius: var(--elp-radius, 16px);
  background: var(--elp-surface, #fff);
  box-shadow: var(--elp-shadow-soft, 0 4px 16px rgb(15 23 42 / 5%));
}

.chapter-title {
  display: flex;
  min-width: 0;
  align-items: center;
  gap: 9px;
}

.chapter-index {
  color: var(--elp-primary, #2563eb);
  font-size: 11px;
  font-weight: 750;
  letter-spacing: 0.08em;
}

.chapter-heading h3 {
  overflow: hidden;
  color: var(--elp-navy, #101d3f);
  font-size: 16px;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.videos {
  display: grid;
  gap: 8px;
  margin: 0;
  padding: 0;
  list-style: none;
}

.videos li {
  display: grid;
  gap: 12px;
  padding: 11px 12px;
  border: 1px solid #edf1f6;
  border-radius: 10px;
  background: #fbfcfe;
}

.video-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 14px;
}

.inline-edit-form {
  display: grid;
  grid-template-columns: minmax(0, 1fr) 120px auto auto;
  align-items: end;
  gap: 10px;
  padding: 12px;
  border: 1px solid #e8eef6;
  border-radius: 10px;
  background: var(--elp-surface-soft, #f8fafc);
}

.inline-field {
  display: grid;
  min-width: 0;
  gap: 6px;
}

.inline-field label {
  color: #334155;
  font-size: 11px;
  font-weight: 600;
}

.inline-field :deep(.el-input-number) {
  width: 100%;
}

.enabled-switch {
  margin-bottom: 6px;
}

.video-copy {
  display: grid;
  min-width: 0;
  gap: 4px;
}

.video-copy strong {
  overflow: hidden;
  color: var(--elp-text, #172033);
  font-size: 13px;
  font-weight: 600;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.video-copy span {
  color: var(--elp-muted, #64748b);
  font-size: 11px;
}

.videos .video-empty {
  justify-content: center;
  color: var(--elp-muted, #64748b);
  font-size: 12px;
}

@media (max-width: 720px) {
  .chapter-form,
  .inline-edit-form {
    grid-template-columns: 1fr;
  }

  .video-row {
    align-items: flex-start;
    flex-wrap: wrap;
  }

  .enabled-switch {
    margin-bottom: 0;
  }
}
</style>
