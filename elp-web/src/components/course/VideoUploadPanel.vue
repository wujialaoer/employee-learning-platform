<script setup lang="ts">
import { computed, ref } from 'vue'

import { describeManagementError } from '@/api/management/courses'
import {
  completeUpload,
  initializeUpload,
  MediaUploadError,
  uploadToMinio,
} from '@/api/media/upload'
import type { UploadCompleteData, UploadData } from '@/api/media/types'

const props = defineProps<{
  courseId: string
  chapterId: string
  disabled?: boolean
}>()

const emit = defineEmits<{
  complete: [data: UploadCompleteData]
}>()

const file = ref<File | null>(null)
const title = ref('')
const uploading = ref(false)
const progress = ref(0)
const statusText = ref('请选择 MP4 文件。')
const errorMessage = ref('')
const contract = ref<UploadData | null>(null)
const canSubmit = computed(() => Boolean(file.value) && !uploading.value && !props.disabled)

function formatBytes(value: number): string {
  if (value < 1024) return `${value} B`
  if (value < 1024 * 1024) return `${(value / 1024).toFixed(1)} KB`
  return `${(value / 1024 / 1024).toFixed(1)} MB`
}

function chooseFile(event: Event): void {
  const selected = (event.target as HTMLInputElement).files?.[0] ?? null
  file.value = selected
  contract.value = null
  progress.value = 0
  errorMessage.value = ''
  if (!selected) {
    title.value = ''
    statusText.value = '请选择 MP4 文件。'
    return
  }
  title.value = selected.name.replace(/\.mp4$/i, '')
  if (selected.type !== 'video/mp4') {
    errorMessage.value = '仅支持 video/mp4 文件。'
    statusText.value = '文件类型不受支持。'
    return
  }
  statusText.value = `已选择 ${selected.name}（${formatBytes(selected.size)}）。`
}

async function submit(): Promise<void> {
  const selected = file.value
  if (!selected || uploading.value || props.disabled) return
  if (!title.value.trim()) {
    errorMessage.value = '请输入视频标题。'
    return
  }
  uploading.value = true
  progress.value = 0
  errorMessage.value = ''
  statusText.value = '正在初始化上传……'
  try {
    contract.value = await initializeUpload(props.courseId, {
      chapterId: props.chapterId,
      title: title.value.trim(),
      fileName: selected.name,
      sizeBytes: selected.size,
      contentType: selected.type,
    })
    if (selected.size < contract.value.minSizeBytes || selected.size > contract.value.maxSizeBytes) {
      throw new MediaUploadError('UPLOAD_SIZE_INVALID', '文件大小不在允许范围内。')
    }
    statusText.value = '正在上传到对象存储……'
    await uploadToMinio(contract.value, selected, (event) => {
      progress.value = event.total ? Math.round((event.loaded / event.total) * 100) : 0
    })
    statusText.value = '上传完成，正在确认处理……'
    const result = await completeUpload(
      props.courseId,
      contract.value.videoId,
      contract.value.uploadId,
    )
    progress.value = 100
    statusText.value = '上传已确认，视频进入异步处理。'
    emit('complete', result)
  } catch (error) {
    const display =
      error instanceof MediaUploadError
        ? { code: error.code, message: error.message }
        : describeManagementError(error)
    errorMessage.value =
      display.code === 'UPLOAD_TOO_LARGE'
        ? '文件超过允许大小，请重新选择。'
        : display.code === 'UNSUPPORTED_MEDIA_TYPE'
          ? '文件类型不受支持，仅支持 MP4。'
          : display.code === 'STORAGE_QUOTA_EXCEEDED'
            ? '存储配额不足，请先清理旧视频。'
            : display.code === 'UPLOAD_URL_EXPIRED'
              ? '上传地址已失效，请重新上传。'
              : display.code === 'NETWORK_ERROR'
                ? '网络中断，请重新上传；系统会生成新的幂等键。'
                : display.message
    statusText.value = '上传失败，请重试。'
    contract.value = null
  } finally {
    uploading.value = false
  }
}
</script>

<template>
  <section class="upload-panel" aria-labelledby="upload-title">
    <h3 id="upload-title">上传视频</h3>
    <label for="video-file">选择 MP4 文件</label>
    <input
      id="video-file"
      type="file"
      accept="video/mp4"
      :disabled="disabled || uploading"
      @change="chooseFile"
    />

    <label for="video-title">视频标题</label>
    <input
      id="video-title"
      v-model="title"
      name="videoTitle"
      maxlength="100"
      :disabled="disabled || uploading"
    />

    <p class="status" role="status" aria-live="polite">{{ statusText }}</p>
    <p v-if="errorMessage" class="error" role="alert" aria-live="assertive">{{ errorMessage }}</p>
    <progress v-if="uploading || progress === 100" :value="progress" max="100">{{ progress }}%</progress>

    <button type="button" class="primary" :disabled="!canSubmit" @click="submit">
      {{ uploading ? '正在上传' : '开始上传' }}
    </button>

    <p v-if="contract" class="quota">
      配额：{{ formatBytes(contract.usedBytes) }} / {{ formatBytes(contract.quotaBytes) }}
    </p>
    <p class="hint">仅支持单次 POST 上传，不支持分片、断点续传或 PUT。</p>
  </section>
</template>

<style scoped>
.upload-panel {
  display: grid;
  gap: 8px;
  padding: 14px;
  border: 1px solid #e5e7eb;
  border-radius: 8px;
  background: #f9fafb;
}

.upload-panel h3 {
  margin: 0 0 4px;
  font-size: 15px;
}

.upload-panel input:not([type='file']) {
  width: 100%;
  padding: 8px 10px;
  border: 1px solid #d1d5db;
  border-radius: 6px;
}

.status,
.hint,
.quota {
  margin: 0;
  color: #6b7280;
  font-size: 13px;
}

.error {
  margin: 0;
  color: #b91c1c;
  font-size: 13px;
}

progress {
  width: 100%;
}

.primary {
  justify-self: start;
  padding: 8px 14px;
  border: 0;
  border-radius: 6px;
  background: #409eff;
  color: #fff;
  cursor: pointer;
}

.primary:disabled {
  opacity: 0.55;
  cursor: not-allowed;
}
</style>
