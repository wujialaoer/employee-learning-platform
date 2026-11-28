<script setup lang="ts">
import { computed, ref, watch } from 'vue'

import type { CourseCoverData } from '@/api/management/types'

const props = defineProps<{
  cover: CourseCoverData
  alt?: string
}>()
const failed = ref(false)
const placeholderUrl = '/api/v1/files/course-covers/placeholder'
const source = computed(() => {
  if (failed.value || !props.cover.url) return placeholderUrl
  return props.cover.url
})

watch(
  () => props.cover.url,
  () => {
    failed.value = false
  },
)

function onError(): void {
  if (!failed.value) failed.value = true
}
</script>

<template>
  <div class="cover-image" aria-label="课程封面">
    <img :src="source" :alt="alt || '课程封面'" @error="onError" />
    <span v-if="failed && source === placeholderUrl">暂无封面</span>
  </div>
</template>

<style scoped>
.cover-image {
  position: relative;
  display: grid;
  min-height: 80px;
  place-items: center;
  overflow: hidden;
  border-radius: 8px;
  background: #f3f4f6;
  color: #9ca3af;
}

.cover-image img {
  width: 100%;
  height: 100%;
  object-fit: cover;
}

.cover-image span {
  position: absolute;
}
</style>
