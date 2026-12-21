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

const statusLabels: Record<CoursePreviewData['status'], string> = {
  DRAFT: '草稿',
  PENDING_REVIEW: '待审核',
  PUBLISHED: '已发布',
  REJECTED: '已驳回',
  OFFLINE: '已下架',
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
        <el-tag type="primary" effect="plain" size="small">{{ statusLabels[preview.status] }}</el-tag>
        <el-tag :type="preview.sensitivity === 'SENSITIVE' ? 'warning' : 'info'" size="small">
          {{ preview.sensitivity === 'SENSITIVE' ? '敏感' : '普通' }}
        </el-tag>
      </div>
      <p class="summary">{{ preview.summary }}</p>
      <el-descriptions :column="2" :border="false">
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
  display: grid;
  grid-template-columns: 220px minmax(0, 1fr);
  gap: 20px;
  min-width: 0;
  padding: 16px 20px;
  border: 1px solid var(--elp-border);
  border-radius: var(--elp-radius);
  background: #fff;
}

.cover {
  display: grid;
  min-height: 132px;
  place-items: center;
  overflow: hidden;
  border-radius: var(--elp-radius-md);
  background: linear-gradient(135deg, #e8efff, #f4f8ff);
  color: var(--elp-muted);
  font-size: 12px;
}

.cover img {
  width: 100%;
  height: 100%;
  object-fit: cover;
}

.preview-copy {
  min-width: 0;
}

.title-row {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 9px;
}

.title-row h1 {
  margin: 0;
  color: var(--elp-text);
  font-size: 16px;
  font-weight: 600;
  line-height: 1.5;
  overflow-wrap: anywhere;
}

.summary {
  margin: 10px 0 12px;
  color: var(--elp-text-secondary);
  font-size: 13px;
  line-height: 1.8;
  white-space: pre-wrap;
}

.preview-copy :deep(.el-descriptions__table) {
  background: transparent;
}

.preview-copy :deep(.el-descriptions__label) {
  width: 92px;
}

.rejection {
  margin: 12px 0 0;
  color: var(--elp-danger);
  font-size: 13px;
  line-height: 1.7;
  white-space: pre-wrap;
}

@media (max-width: 760px) {
  .preview-header {
    grid-template-columns: 1fr;
    padding: 16px;
  }

  .cover {
    min-height: 200px;
    aspect-ratio: 16 / 9;
  }
}
</style>
