<script setup lang="ts">
import { ref, watch } from 'vue'

import type { CoursePreviewData } from '@/api/management/preview'

const props = defineProps<{ preview: CoursePreviewData }>()
const coverFailed = ref(false)

watch(
  () => props.preview.cover.url,
  () => {
    coverFailed.value = false
  },
)

const assistLabels: Record<CoursePreviewData['learningAssist']['status'], string> = {
  DISABLED: '已禁用',
  PENDING: '待处理',
  PROCESSING: '处理中',
  READY: '已就绪',
  EMPTY: '暂无内容',
  FAILED: '生成失败',
}
</script>

<template>
  <section class="preview-header" aria-labelledby="preview-title">
    <div class="cover" aria-label="课程封面">
      <img v-if="preview.cover.url && !coverFailed" :src="preview.cover.url" alt="" @error="coverFailed = true" />
      <span v-else>暂无封面</span>
    </div>
    <div class="preview-copy">
      <div class="title-row">
        <h1 id="preview-title">{{ preview.title }}</h1>
        <el-tag size="small">{{ preview.status }}</el-tag>
        <el-tag :type="preview.sensitivity === 'SENSITIVE' ? 'warning' : 'info'" size="small">
          {{ preview.sensitivity === 'SENSITIVE' ? '敏感' : '普通' }}
        </el-tag>
      </div>
      <p class="summary">{{ preview.summary }}</p>
      <el-descriptions :column="2" border>
        <el-descriptions-item label="分类">{{ preview.category.name }}</el-descriptions-item>
        <el-descriptions-item label="讲师">{{ preview.lecturer.displayName }}</el-descriptions-item>
        <el-descriptions-item label="学员可见">{{ preview.visibleToLearner ? '是' : '否' }}</el-descriptions-item>
        <el-descriptions-item label="学习辅助">{{ assistLabels[preview.learningAssist.status] }}</el-descriptions-item>
        <el-descriptions-item label="有效视频">{{ preview.validVideoCount }}</el-descriptions-item>
        <el-descriptions-item label="已完成视频记录">{{ preview.completedVideoRecordCount }}</el-descriptions-item>
      </el-descriptions>
      <p v-if="preview.rejectionReason" class="rejection">驳回原因：{{ preview.rejectionReason }}</p>
    </div>
  </section>
</template>

<style scoped>
.preview-header {
  display: flex;
  gap: 22px;
  min-width: 0;
}

.cover {
  display: grid;
  flex: 0 0 240px;
  height: 150px;
  place-items: center;
  overflow: hidden;
  border-radius: 10px;
  background: #f3f4f6;
  color: #9ca3af;
}

.cover img {
  width: 100%;
  height: 100%;
  object-fit: cover;
}

.preview-copy {
  min-width: 0;
  flex: 1;
}

.title-row {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 10px;
}

.title-row h1 {
  margin: 0;
  font-size: 22px;
}

.summary {
  margin: 14px 0;
  color: #374151;
  white-space: pre-wrap;
}

.rejection {
  color: #b91c1c;
}

@media (max-width: 760px) {
  .preview-header {
    flex-direction: column;
  }

  .cover {
    flex-basis: auto;
    width: 100%;
  }
}
</style>
