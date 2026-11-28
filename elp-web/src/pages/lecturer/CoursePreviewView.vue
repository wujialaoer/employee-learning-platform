<script setup lang="ts">
import { computed, onMounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'

import { loginLocation } from '@/api/auth/redirect'
import { isSessionLost } from '@/api/auth/auth'
import { describeManagementError } from '@/api/management/courses'
import { getCoursePreview, type CoursePreviewData } from '@/api/management/preview'
import CoursePreviewDirectory from '@/components/course/CoursePreviewDirectory.vue'
import CoursePreviewHeader from '@/components/course/CoursePreviewHeader.vue'
import CoursePreviewPlayer from '@/components/course/CoursePreviewPlayer.vue'
import { useUserStore } from '@/stores/user'

const route = useRoute()
const router = useRouter()
const userStore = useUserStore()
const courseId = ref('')
const preview = ref<CoursePreviewData | null>(null)
const selectedVideoId = ref('')
const loading = ref(false)
const errorMessage = ref('')
const statusText = ref('正在加载课程预览……')

const selectedVideo = computed(
  () => preview.value?.videos.find((video) => video.id === selectedVideoId.value) ?? null,
)

function selectInitialVideo(data: CoursePreviewData): void {
  selectedVideoId.value =
    data.videos.find((video) => video.enabled && video.status === 'READY')?.id ??
    data.videos.find((video) => video.enabled)?.id ??
    ''
}

async function loadPreview(): Promise<void> {
  if (!courseId.value || loading.value) return
  loading.value = true
  errorMessage.value = ''
  statusText.value = '正在加载课程预览……'
  try {
    const data = await getCoursePreview(courseId.value)
    preview.value = data
    selectInitialVideo(data)
    statusText.value = '课程预览已加载；预览不会写入学习进度或统计。'
  } catch (error) {
    if (isSessionLost(error)) {
      userStore.clearSession()
      await router.replace(loginLocation(`/lecturer/courses/${courseId.value}/preview`))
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
    statusText.value = '课程预览加载失败，请重试。'
  } finally {
    loading.value = false
  }
}

function goBack(): void {
  void router.push('/lecturer/courses')
}

watch(
  () => route.params.courseId,
  () => {
    courseId.value = typeof route.params.courseId === 'string' ? route.params.courseId : ''
    preview.value = null
    selectedVideoId.value = ''
    void loadPreview()
  },
)

onMounted(() => {
  courseId.value = typeof route.params.courseId === 'string' ? route.params.courseId : ''
  void loadPreview()
})
</script>

<template>
  <main class="page-stack preview-page">
    <div class="page-heading">
      <div>
        <h1>课程预览</h1>
        <p class="muted">只读预览，不创建学习会话、不保存进度、不计入学习统计。</p>
      </div>
      <el-button @click="goBack">返回课程列表</el-button>
    </div>

    <p class="page-status" role="status" aria-live="polite">{{ statusText }}</p>
    <el-alert
      v-if="errorMessage"
      type="error"
      :closable="false"
      show-icon
      title="课程预览加载失败"
      :description="errorMessage"
    >
      <el-button type="primary" plain :loading="loading" @click="loadPreview">重新加载</el-button>
    </el-alert>

    <el-skeleton v-if="loading && !preview" :rows="8" animated />

    <template v-else-if="preview">
      <el-card>
        <CoursePreviewHeader :preview="preview" />
      </el-card>
      <div class="preview-grid">
        <el-card class="directory-card">
          <CoursePreviewDirectory
            :chapters="preview.chapters"
            :videos="preview.videos"
            :selected-video-id="selectedVideoId"
            @select="selectedVideoId = $event"
          />
        </el-card>
        <el-card class="player-card">
          <CoursePreviewPlayer :course-id="preview.id" :video="selectedVideo" />
        </el-card>
      </div>
    </template>
  </main>
</template>

<style scoped>
.page-stack {
  display: grid;
  gap: 18px;
  max-width: 1280px;
  margin: 0 auto;
  padding: 24px 18px;
}

.page-heading {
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

.preview-grid {
  display: grid;
  grid-template-columns: minmax(260px, 0.8fr) minmax(0, 2fr);
  gap: 18px;
}

.directory-card,
.player-card {
  min-width: 0;
}

@media (max-width: 860px) {
  .preview-grid {
    grid-template-columns: 1fr;
  }
}
</style>
