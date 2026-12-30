<script setup lang="ts">
import { computed } from 'vue'

import type { CourseDetailData } from '@/api/management/types'
import { COURSE_STATUS_LABELS } from '@/constants/course'
import { formatDateTime } from '@/utils/format'

const props = defineProps<{
  course: CourseDetailData
  canSubmitReview: boolean
  submittingReview: boolean
}>()

const emit = defineEmits<{
  preview: []
  'submit-review': []
}>()

const enabledChapterCount = computed(
  () => props.course.chapters.filter((chapter) => chapter.enabled).length,
)
const readyVideoCount = computed(
  () => props.course.videos.filter((video) => video.enabled && video.status === 'READY').length,
)
</script>

<template>
  <section class="surface-panel tab-panel review-panel">
    <div class="panel-heading">
      <div>
        <h2>预览与审核</h2>
        <p>提交审核前请确认至少存在 1 个启用章节，且每个启用章节至少包含 1 个已就绪视频。</p>
      </div>
    </div>
    <el-descriptions :column="2" border>
      <el-descriptions-item label="当前状态">{{ COURSE_STATUS_LABELS[course.status] }}</el-descriptions-item>
      <el-descriptions-item label="当前版本">v{{ course.version }}</el-descriptions-item>
      <el-descriptions-item label="启用章节数">{{ enabledChapterCount }}</el-descriptions-item>
      <el-descriptions-item label="已就绪视频数">{{ readyVideoCount }}</el-descriptions-item>
      <el-descriptions-item label="封面状态">{{ course.cover.status }}</el-descriptions-item>
      <el-descriptions-item label="提交时间">{{ formatDateTime(course.submittedAt) }}</el-descriptions-item>
    </el-descriptions>
    <el-alert
      v-if="course.rejectionReason"
      type="error"
      :closable="false"
      show-icon
      title="上次驳回原因"
      :description="course.rejectionReason"
      class="review-rejection"
    />
    <div class="review-actions">
      <el-button v-if="course.capabilities.canPreview" plain @click="emit('preview')">打开课程预览</el-button>
      <el-button
        v-if="canSubmitReview"
        type="primary"
        :loading="submittingReview"
        @click="emit('submit-review')"
      >
        提交审核
      </el-button>
    </div>
  </section>
</template>

<style scoped>
.review-rejection {
  margin-top: 12px;
}

.review-actions {
  display: flex;
  gap: 10px;
  margin-top: 16px;
}
</style>
