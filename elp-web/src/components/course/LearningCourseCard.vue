<script setup lang="ts">
import { ref, watch } from 'vue'

import type { MyLearningItem } from '@/api/learning/types'

const props = defineProps<{ item: MyLearningItem }>()
const emit = defineEmits<{
  action: [courseId: string]
  detail: [courseId: string]
}>()

const coverFailed = ref(false)
watch(
  () => props.item.cover.url,
  () => {
    coverFailed.value = false
  },
)

function formatTime(value: string): string {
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
  <article class="learning-card">
    <div class="cover" aria-label="课程封面">
      <img v-if="item.cover.url && !coverFailed" :src="item.cover.url" alt="" @error="coverFailed = true" />
      <span v-else>暂无封面</span>
      <span class="status-badge" :class="item.status === 'COMPLETED' ? 'done' : 'doing'">
        {{ item.status === 'COMPLETED' ? '已完成' : '学习中' }}
      </span>
      <div class="cover-overlay" aria-hidden="true">
        <span>{{ item.status === 'COMPLETED' ? '复习课程' : '继续学习' }}</span>
      </div>
    </div>
    <div class="copy">
      <h2>{{ item.courseTitle }}</h2>
      <p class="muted">{{ item.category.name }} · {{ item.lecturer.displayName }}</p>
      <p class="muted">
        {{ item.status === 'COMPLETED' ? '已完成' : '学习中' }} ·
        已完成视频 {{ item.completedVideoCount }} / 有效视频 {{ item.totalVideoCount }}
      </p>
      <p class="muted">最近学习：{{ formatTime(item.lastLearnedAt) }}</p>
      <div class="actions">
        <el-button type="primary" size="small" @click="emit('action', item.courseId)">
          {{ item.action === 'REVIEW' ? '复习课程' : '继续学习' }}
        </el-button>
        <el-button size="small" @click="emit('detail', item.courseId)">查看详情</el-button>
      </div>
    </div>
  </article>
</template>

<style scoped>
.learning-card {
  position: relative;
  display: flex;
  gap: 16px;
  padding: 16px;
  border: 1px solid #e5e7eb;
  border-radius: 12px;
  background: #fff;
  transition: box-shadow 0.2s ease, transform 0.2s ease, border-color 0.2s ease;
}

.learning-card:hover {
  border-color: #bfdbfe;
  box-shadow: 0 10px 24px rgb(15 23 42 / 10%);
  transform: translateY(-2px);
}

.cover {
  position: relative;
  display: grid;
  flex: 0 0 150px;
  height: 100px;
  place-items: center;
  overflow: hidden;
  border-radius: 8px;
  background: #f3f4f6;
  color: #9ca3af;
}

.cover-overlay {
  position: absolute;
  inset: 0;
  display: grid;
  place-items: center;
  background: rgb(17 24 39 / 45%);
  color: #fff;
  font-size: 13px;
  letter-spacing: 2px;
  opacity: 0;
  transition: opacity 0.2s ease;
}

.status-badge {
  position: absolute;
  top: 8px;
  left: 8px;
  padding: 2px 8px;
  border-radius: 999px;
  font-size: 12px;
  color: #fff;
}

.status-badge.doing {
  background: #2563eb;
}

.status-badge.done {
  background: #059669;
}

.learning-card:hover .cover-overlay,
.learning-card:focus-within .cover-overlay {
  opacity: 1;
}

.cover img {
  width: 100%;
  height: 100%;
  object-fit: cover;
}

.copy {
  min-width: 0;
  flex: 1;
}

.copy h2 {
  margin: 0;
  font-size: 17px;
}

.muted {
  margin: 7px 0 0;
  color: #6b7280;
  font-size: 13px;
}

.actions {
  display: flex;
  gap: 8px;
  margin-top: 12px;
}

@media (max-width: 720px) {
  .learning-card {
    flex-direction: column;
  }

  .cover {
    flex-basis: auto;
    width: 100%;
  }
}
</style>
