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
  display: flex;
  gap: 16px;
  padding: 16px;
  border: 1px solid #e5e7eb;
  border-radius: 10px;
  background: #fff;
}

.cover {
  display: grid;
  flex: 0 0 150px;
  height: 100px;
  place-items: center;
  overflow: hidden;
  border-radius: 8px;
  background: #f3f4f6;
  color: #9ca3af;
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
