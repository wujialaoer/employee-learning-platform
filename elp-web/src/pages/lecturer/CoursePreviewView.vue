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

function goEdit(): void {
  if (preview.value) void router.push(`/lecturer/courses/${preview.value.id}/edit`)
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
    <header class="page-heading">
      <div class="page-heading-copy">
        <span class="page-eyebrow">课程预览</span>
        <h1>{{ preview?.title || '课程预览' }}</h1>
        <p class="muted">只读预览，不创建学习会话、不保存进度、不计入学习统计。</p>
      </div>
      <div class="page-actions">
        <el-button @click="goBack">返回课程列表</el-button>
        <el-button v-if="preview?.capabilities.canEdit" type="primary" plain @click="goEdit">编辑课程</el-button>
      </div>
    </header>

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

    <div v-if="loading && !preview" class="surface-panel skeleton-panel">
      <el-skeleton :rows="8" animated aria-label="正在加载课程预览" />
    </div>

    <template v-else-if="preview">
      <section class="preview-hero" aria-label="课程预览信息">
        <CoursePreviewHeader :preview="preview" />
      </section>
      <div class="preview-grid">
        <section class="surface-panel directory-card" aria-label="章节目录">
          <CoursePreviewDirectory
            :chapters="preview.chapters"
            :videos="preview.videos"
            :selected-video-id="selectedVideoId"
            @select="selectedVideoId = $event"
          />
        </section>
        <section class="surface-panel player-card" aria-label="视频预览">
          <CoursePreviewPlayer :course-id="preview.id" :video="selectedVideo" />
        </section>
      </div>
    </template>
  </main>
</template>

<style scoped>
.preview-page {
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

.skeleton-panel,
.directory-card,
.player-card {
  min-width: 0;
  padding: 22px;
}

.preview-hero {
  min-width: 0;
}

.preview-hero :deep(.preview-header) {
  gap: 22px;
  padding: 22px;
  border: 1px solid var(--elp-border);
  border-radius: var(--elp-radius);
  background:
    radial-gradient(circle at 100% 0%, rgb(37 99 235 / 8%), transparent 38%),
    var(--elp-surface);
  box-shadow: var(--elp-shadow-soft);
}

.preview-hero :deep(.cover) {
  flex-basis: 230px;
  height: 145px;
  border-radius: 12px;
  background: var(--elp-bg);
  color: var(--elp-muted);
}

.preview-hero :deep(.title-row h1) {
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

.preview-hero :deep(.summary) {
  color: var(--elp-text);
  line-height: 1.75;
}

.preview-hero :deep(.el-descriptions) {
  border-color: var(--elp-border);
  border-radius: 12px;
  overflow: hidden;
}

.preview-hero :deep(.el-descriptions__label) {
  background: var(--elp-surface-soft);
}

.preview-hero :deep(.rejection) {
  color: var(--elp-danger);
}

.preview-grid {
  display: grid;
  min-width: 0;
  grid-template-columns: minmax(270px, 0.78fr) minmax(0, 1.65fr);
  gap: 20px;
  align-items: start;
}

.directory-card :deep(.directory h2),
.player-card :deep(.player h2) {
  margin: 0 0 16px;
  color: var(--elp-navy);
  font-size: 18px;
}

.directory-card :deep(.empty) {
  color: var(--elp-muted);
}

.directory-card :deep(.chapter h3) {
  color: var(--elp-navy);
}

.directory-card :deep(.video-item) {
  border-color: var(--elp-border);
  border-radius: 10px;
  background: var(--elp-surface);
  color: var(--elp-text);
  transition: border-color 0.18s ease, background-color 0.18s ease;
}

.directory-card :deep(.video-item:hover),
.directory-card :deep(.video-item:focus-visible) {
  border-color: var(--elp-primary);
  outline-color: var(--elp-primary);
  background: var(--elp-primary-soft);
}

.directory-card :deep(.video-item.selected) {
  border-color: var(--elp-primary);
  background: var(--elp-primary-soft);
  color: var(--elp-primary-dark);
}

.directory-card :deep(.video-item small) {
  color: var(--elp-muted);
}

.player-card :deep(.player-state) {
  min-height: 220px;
  border-color: var(--elp-border);
  border-radius: 12px;
  background: var(--elp-surface-soft);
  color: var(--elp-muted);
}

.player-card :deep(.video) {
  border-radius: 12px;
  background: var(--elp-navy-deep);
}

@media (max-width: 900px) {
  .preview-grid {
    grid-template-columns: 1fr;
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

  .preview-hero :deep(.preview-header) {
    flex-direction: column;
  }

  .preview-hero :deep(.cover) {
    flex-basis: auto;
    width: 100%;
    height: auto;
    aspect-ratio: 16 / 9;
  }
}

@media (max-width: 480px) {
  .skeleton-panel,
  .directory-card,
  .player-card,
  .preview-hero :deep(.preview-header) {
    padding: 18px;
  }
}

@media (prefers-reduced-motion: reduce) {
  .directory-card :deep(.video-item) {
    transition: none;
  }
}
</style>
