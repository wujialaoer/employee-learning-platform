<script setup lang="ts">
import type { ManagementCourseItem } from '@/api/management/types'

const props = withDefaults(
  defineProps<{
    items: ManagementCourseItem[]
    loading?: boolean
    emptyText?: string
    canCreate?: boolean
  }>(),
  { loading: false, emptyText: '暂无课程。', canCreate: true },
)

const emit = defineEmits<{
  create: []
  edit: [courseId: string]
  preview: [courseId: string]
}>()

const statusLabels: Record<ManagementCourseItem['status'], string> = {
  DRAFT: '草稿',
  PENDING_REVIEW: '待审核',
  PUBLISHED: '已发布',
  REJECTED: '已驳回',
  OFFLINE: '已下架',
}

const statusTypes: Record<ManagementCourseItem['status'], 'info' | 'warning' | 'success' | 'danger'> = {
  DRAFT: 'info',
  PENDING_REVIEW: 'warning',
  PUBLISHED: 'success',
  REJECTED: 'danger',
  OFFLINE: 'info',
}

function formatDateTime(value: string | null): string {
  if (!value) return '—'
  const date = new Date(value)
  if (Number.isNaN(date.getTime())) return value
  return new Intl.DateTimeFormat('zh-CN', {
    timeZone: 'Asia/Shanghai',
    year: 'numeric',
    month: '2-digit',
    day: '2-digit',
    hour: '2-digit',
    minute: '2-digit',
    hour12: false,
  }).format(date)
}
</script>

<template>
  <section class="course-list" aria-busy="props.loading">
    <div v-if="props.loading" class="list-state" role="status">正在加载课程……</div>
    <div v-else-if="props.items.length === 0" class="list-state" role="status">{{ props.emptyText }}</div>

    <article v-for="course in props.items" :key="course.courseId" class="course-item">
      <div class="cover" aria-label="课程封面">
        <img v-if="course.cover.url" :src="course.cover.url" alt="" />
        <span v-else>暂无封面</span>
      </div>

      <div class="course-body">
        <div class="course-title-row">
          <h3>{{ course.courseTitle }}</h3>
          <el-tag :type="course.sensitivity === 'SENSITIVE' ? 'warning' : 'info'" size="small">
            {{ course.sensitivity === 'SENSITIVE' ? '敏感' : '普通' }}
          </el-tag>
          <el-tag :type="statusTypes[course.status]" size="small">{{ statusLabels[course.status] }}</el-tag>
        </div>

        <p class="course-meta">
          分类：{{ course.category.name }}　讲师：{{ course.lecturer.displayName }}
        </p>
        <p class="course-meta">
          已完成视频记录 {{ course.completedVideoRecordCount }} / 有效视频 {{ course.validVideoCount }}
          　学习人数 {{ course.learnerCount }}
        </p>
        <p class="course-meta">
          提交时间：{{ formatDateTime(course.submittedAt) }}　审核时间：{{ formatDateTime(course.reviewedAt) }}
        </p>
        <p v-if="course.rejectionReason" class="rejection">驳回原因：{{ course.rejectionReason }}</p>

        <div class="course-actions">
          <el-button
            v-if="course.capabilities.canEdit"
            type="primary"
            size="small"
            @click="emit('edit', course.courseId)"
          >
            编辑
          </el-button>
          <el-button
            v-if="course.capabilities.canPreview"
            size="small"
            @click="emit('preview', course.courseId)"
          >
            预览
          </el-button>
          <el-tag v-if="!course.capabilities.canEdit" type="info" size="small">只读</el-tag>
        </div>
      </div>
    </article>

    <div v-if="props.canCreate && !props.loading && props.items.length === 0" class="empty-action">
      <el-button type="primary" @click="emit('create')">创建课程</el-button>
    </div>
  </section>
</template>

<style scoped>
.course-list {
  display: grid;
  gap: 14px;
}

.list-state {
  display: grid;
  justify-items: center;
  gap: 8px;
  padding: 40px 24px;
  border: 1px dashed var(--elp-border, #e5eaf2);
  border-radius: var(--elp-radius, 16px);
  background: var(--elp-surface, #fff);
  color: var(--elp-muted, #64748b);
  font-size: 13px;
  text-align: center;
}

.course-item {
  display: flex;
  gap: 18px;
  padding: 18px;
  border: 1px solid var(--elp-border, #e5eaf2);
  border-radius: var(--elp-radius, 16px);
  background: var(--elp-surface, #fff);
  box-shadow: var(--elp-shadow-soft, 0 4px 16px rgb(15 23 42 / 5%));
  transition: border-color 0.18s ease, box-shadow 0.18s ease, transform 0.18s ease;
}

.course-item:hover {
  border-color: #bfdbfe;
  box-shadow: var(--elp-shadow, 0 12px 32px rgb(15 23 42 / 8%));
  transform: translateY(-2px);
}

.cover {
  position: relative;
  display: grid;
  flex: 0 0 168px;
  height: 112px;
  place-items: center;
  overflow: hidden;
  border-radius: 12px;
  background: linear-gradient(145deg, #eff6ff, #e2e8f0);
  color: var(--elp-muted, #64748b);
  font-size: 12px;
}

.cover img {
  width: 100%;
  height: 100%;
  object-fit: cover;
}

.course-body {
  min-width: 0;
  flex: 1;
}

.course-title-row,
.course-actions {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 8px;
}

.course-title-row h3 {
  margin: 0 8px 0 0;
  color: var(--elp-navy, #101d3f);
  font-size: 17px;
  line-height: 1.45;
}

.course-meta,
.rejection {
  margin: 8px 0 0;
  color: var(--elp-muted, #64748b);
  font-size: 12px;
  line-height: 1.65;
}

.rejection {
  padding: 8px 10px;
  border-radius: 8px;
  background: #fef2f2;
  color: #b91c1c;
}

.course-actions {
  margin-top: 14px;
}

.empty-action {
  text-align: center;
}

@media (max-width: 640px) {
  .course-item {
    flex-direction: column;
  }

  .cover {
    flex-basis: auto;
    width: 100%;
    aspect-ratio: 16 / 9;
    height: auto;
  }
}

@media (prefers-reduced-motion: reduce) {
  .course-item {
    transition: none;
  }

  .course-item:hover {
    transform: none;
  }
}
</style>
