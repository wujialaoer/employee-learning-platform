<script setup lang="ts">
import { computed, reactive, ref } from 'vue'

import { describeManagementError } from '@/api/management/courses'
import type { CourseDetailData } from '@/api/management/types'
import { createChapter, deleteChapter, deleteVideo } from '@/api/media/upload'
import VideoProcessingStatus from '@/components/course/VideoProcessingStatus.vue'
import VideoUploadPanel from '@/components/course/VideoUploadPanel.vue'

const props = defineProps<{
  course: CourseDetailData
}>()

const emit = defineEmits<{
  changed: []
}>()

const chapterForm = reactive({ title: '', sortOrder: 1 })
const busy = ref(false)
const errorMessage = ref('')
const statusText = ref('')
const structureLocked = ref(false)
const editable = computed(() => props.course.capabilities.canEdit && !structureLocked.value)

async function addChapter(): Promise<void> {
  if (busy.value || !editable || !chapterForm.title.trim()) return
  busy.value = true
  errorMessage.value = ''
  try {
    await createChapter(props.course.id, {
      title: chapterForm.title.trim(),
      sortOrder: chapterForm.sortOrder,
      enabled: true,
    })
    chapterForm.title = ''
    chapterForm.sortOrder += 1
    statusText.value = '章节已创建。'
    emit('changed')
  } catch (error) {
    const display = describeManagementError(error)
    errorMessage.value = display.message
    if (display.code === 'COURSE_HAS_LEARNING_HISTORY') {
      structureLocked.value = true
      statusText.value = '课程已有学习记录，结构已冻结；如需调整请新建课程。'
    }
  } finally {
    busy.value = false
  }
}

async function removeChapter(chapterId: string): Promise<void> {
  if (!window.confirm('删除章节会同时删除其下视频并清理关联任务，确认继续？')) return
  busy.value = true
  errorMessage.value = ''
  try {
    await deleteChapter(props.course.id, chapterId)
    statusText.value = '章节已删除。'
    emit('changed')
  } catch (error) {
    const display = describeManagementError(error)
    errorMessage.value = display.message
    if (display.code === 'COURSE_HAS_LEARNING_HISTORY') {
      structureLocked.value = true
      statusText.value = '课程已有学习记录，结构已冻结；如需调整请新建课程。'
    }
  } finally {
    busy.value = false
  }
}

async function removeVideo(videoId: string): Promise<void> {
  if (!window.confirm('删除视频会取消关联任务并释放配额，确认继续？')) return
  busy.value = true
  errorMessage.value = ''
  try {
    await deleteVideo(props.course.id, videoId)
    statusText.value = '视频已删除。'
    emit('changed')
  } catch (error) {
    const display = describeManagementError(error)
    errorMessage.value = display.message
    if (display.code === 'COURSE_HAS_LEARNING_HISTORY') {
      structureLocked.value = true
      statusText.value = '课程已有学习记录，结构已冻结；如需调整请新建课程。'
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
    <div v-if="!course.capabilities.canEdit || structureLocked" class="notice" role="note">
      当前课程结构只读。已有学习记录时不能新增、删除章节/视频或修改启停状态。
    </div>

    <form v-if="editable" class="chapter-form" @submit.prevent="addChapter">
      <label for="chapter-title">新章节标题</label>
      <input id="chapter-title" v-model="chapterForm.title" name="chapterTitle" maxlength="100" :disabled="busy" />
      <label for="chapter-sort">排序</label>
      <input id="chapter-sort" v-model.number="chapterForm.sortOrder" name="chapterSort" type="number" min="0" :disabled="busy" />
      <button type="submit" class="primary" :disabled="busy || !chapterForm.title.trim()">添加章节</button>
    </form>

    <article v-for="chapter in course.chapters" :key="chapter.id" class="chapter">
      <div class="chapter-heading">
        <h3>{{ chapter.title }}</h3>
        <button v-if="editable" type="button" class="danger" :disabled="busy" @click="removeChapter(chapter.id)">删除章节</button>
      </div>
      <p v-if="!chapter.enabled" class="muted">章节已停用</p>
      <ul class="videos">
        <li v-for="video in course.videos.filter((item) => item.chapterId === chapter.id)" :key="video.id">
          <span>{{ video.title }} · {{ video.status }} · {{ video.enabled ? '启用' : '停用' }}</span>
          <VideoProcessingStatus :course-id="course.id" :video-id="video.id" />
          <button v-if="editable" type="button" class="danger" :disabled="busy" @click="removeVideo(video.id)">删除视频</button>
        </li>
      </ul>
      <VideoUploadPanel
        v-if="editable && chapter.enabled"
        :course-id="course.id"
        :chapter-id="chapter.id"
        :disabled="busy"
        @complete="emit('changed')"
      />
    </article>
  </section>
</template>

<style scoped>
.chapter-tab {
  display: grid;
  gap: 16px;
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

.muted,
.status {
  margin: 0;
  color: #6b7280;
  font-size: 13px;
}

.error,
.notice {
  margin: 0;
  color: #b91c1c;
  font-size: 13px;
}

.notice {
  padding: 10px 12px;
  border: 1px solid #fca5a5;
  border-radius: 6px;
  background: #fef2f2;
}

.chapter-form {
  display: grid;
  grid-template-columns: minmax(0, 1fr) 100px auto;
  align-items: end;
  gap: 8px;
}

.chapter-form input {
  min-width: 0;
  padding: 8px 10px;
  border: 1px solid #d1d5db;
  border-radius: 6px;
}

.chapter {
  display: grid;
  gap: 12px;
  padding: 14px;
  border: 1px solid #e5e7eb;
  border-radius: 8px;
}

.videos {
  display: grid;
  gap: 6px;
  margin: 0;
  padding-left: 20px;
}

.videos li {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
}

.primary,
.danger {
  padding: 7px 12px;
  border: 0;
  border-radius: 6px;
  cursor: pointer;
}

.primary {
  background: #409eff;
  color: #fff;
}

.danger {
  background: #fef2f2;
  color: #b91c1c;
}

.primary:disabled,
.danger:disabled {
  opacity: 0.55;
  cursor: not-allowed;
}
</style>
