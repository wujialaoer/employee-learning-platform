<script setup lang="ts">
import { computed, ref, watch } from 'vue'

import type { CourseCoverData } from '@/api/management/types'

const props = defineProps<{
  cover: CourseCoverData
  alt?: string
}>()
const failed = ref(false)
const placeholderFailed = ref(false)
const placeholderUrl = '/api/v1/files/course-covers/placeholder'
const source = computed(() => {
  if (failed.value) return placeholderUrl
  return props.cover.url
})

watch(
  () => props.cover.url,
  () => {
    failed.value = false
    placeholderFailed.value = false
  },
)

function onError(): void {
  if (!failed.value) {
    failed.value = true
    return
  }
  placeholderFailed.value = true
}
</script>

<template>
  <div class="cover-image" aria-label="课程封面">
    <img
      v-if="source && !placeholderFailed"
      :src="source"
      :alt="alt || '课程封面'"
      @error="onError"
    />
    <span v-else class="cover-placeholder">暂无封面</span>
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
  background: linear-gradient(135deg, #e8efff, #f4f8ff);
  color: var(--elp-muted);
  font-size: 11px;
}

.cover-image img {
  width: 100%;
  height: 100%;
  object-fit: cover;
}

.cover-placeholder {
  position: absolute;
  inset: 0;
  display: grid;
  place-items: center;
}
</style>
