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
  grid-template-columns: 280px minmax(0, 1fr);
  gap: 24px;
  min-width: 0;
  padding: 22px;
  border: 1px solid var(--elp-border, #e5eaf2);
  border-radius: var(--elp-radius, 16px);
  background:
    radial-gradient(circle at 100% 0%, rgb(37 99 235 / 10%), transparent 38%),
    var(--elp-surface, #fff);
  box-shadow: var(--elp-shadow-soft, 0 4px 16px rgb(15 23 42 / 5%));
}

.cover {
  display: grid;
  min-height: 190px;
  place-items: center;
  overflow: hidden;
  border-radius: 14px;
  background: linear-gradient(145deg, var(--elp-navy, #101d3f), var(--elp-primary-dark, #1d4ed8));
  color: rgb(255 255 255 / 72%);
  font-size: 13px;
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
  color: var(--elp-navy, #101d3f);
  font-size: clamp(22px, 2.3vw, 30px);
  line-height: 1.4;
  overflow-wrap: anywhere;
}

.summary {
  margin: 14px 0;
  color: #475569;
  font-size: 14px;
  line-height: 1.85;
  white-space: pre-wrap;
}

.preview-copy :deep(.el-descriptions__table) {
  background: transparent;
}

.preview-copy :deep(.el-descriptions__label) {
  width: 92px;
}

.rejection {
  margin: 14px 0 0;
  padding: 10px 12px;
  border: 1px solid #fecaca;
  border-radius: 10px;
  background: #fef2f2;
  color: #b91c1c;
  font-size: 13px;
  line-height: 1.65;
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
