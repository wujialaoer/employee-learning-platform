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
  <article class="ui-course learning-card">
    <div class="ui-cv">
      <button
        type="button"
        class="cover"
        :aria-label="`查看《${item.courseTitle}》课程详情（${item.status === 'COMPLETED' ? '已完成' : '学习中'}${item.sensitivity === 'SENSITIVE' ? '，敏感课程' : ''}）`"
        @click="emit('detail', item.courseId)"
      >
        <img v-if="item.cover.url && !coverFailed" :src="item.cover.url" alt="" @error="coverFailed = true" />
        <span v-else class="cover-placeholder">暂无封面</span>
      </button>
      <div class="ui-bs">
        <el-tag size="small" :type="item.status === 'COMPLETED' ? 'success' : 'primary'">
          {{ item.status === 'COMPLETED' ? '已完成' : '学习中' }}
        </el-tag>
        <el-tag v-if="item.sensitivity === 'SENSITIVE'" size="small" type="danger">敏感</el-tag>
      </div>
    </div>

    <div class="copy ui-bd">
      <h3 :title="item.courseTitle">{{ item.courseTitle }}</h3>
      <div class="ui-mt">
        <span>{{ item.category.name }}</span>
        <span>{{ item.lecturer.displayName }}</span>
      </div>
      <div class="fact">已完成视频 {{ item.completedVideoCount }} / 有效视频 {{ item.totalVideoCount }}</div>
      <div class="fact">
        最近学习：
        <time :datetime="item.lastLearnedAt">{{ formatTime(item.lastLearnedAt) }}</time>
      </div>
      <div class="ui-ft">
        <el-button type="primary" size="small" @click="emit('action', item.courseId)">
          {{ item.action === 'REVIEW' ? '复习课程' : '继续学习' }}
        </el-button>
        <el-button link type="primary" @click="emit('detail', item.courseId)">查看详情</el-button>
      </div>
    </div>
  </article>
</template>

<style scoped>
/* 设计稿 03 / 04：课程卡片 = 渐变封面（左上角状态标签）+ 标题 + 分类·讲师 + 两行事实 + 操作 */
.learning-card {
  display: flex;
  height: 100%;
  min-width: 0;
  flex-direction: column;
}

.ui-cv {
  position: relative;
  overflow: hidden;
}

.cover {
  display: block;
  width: 100%;
  height: 100%;
  padding: 0;
  border: 0;
  background: transparent;
  cursor: pointer;
}

.cover img {
  display: block;
  width: 100%;
  height: 100%;
  object-fit: cover;
}

.cover-placeholder {
  display: grid;
  height: 100%;
  place-items: center;
  color: var(--elp-muted);
  font-size: 12px;
}

.ui-bs {
  position: absolute;
  top: 10px;
  left: 10px;
  display: flex;
  gap: 6px;
  pointer-events: none;
}

.copy {
  display: flex;
  min-width: 0;
  flex: 1;
  flex-direction: column;
}

.copy h3 {
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.ui-mt span {
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.fact {
  margin-top: 6px;
  color: var(--elp-muted);
  font-size: 12px;
}

.copy .ui-ft {
  margin-top: auto;
  padding-top: 12px;
}

.cover:focus-visible {
  outline-offset: -2px;
}
</style>
