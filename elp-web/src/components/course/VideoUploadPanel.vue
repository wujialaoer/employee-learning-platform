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
const fileInput = ref<HTMLInputElement | null>(null)
const title = ref('')
const uploading = ref(false)
const progress = ref(0)
const completionPending = ref(false)
const completed = ref(false)
const statusText = ref('请选择 MP4 文件。')
const errorMessage = ref('')
const contract = ref<UploadData | null>(null)
const canSubmit = computed(() => Boolean(file.value) && !uploading.value && !props.disabled && !completed.value)
const submitLabel = computed(() => {
  if (completed.value) return '上传已确认'
  if (uploading.value) return completionPending.value ? '正在确认上传' : '正在上传'
  return completionPending.value ? '重试确认上传' : '开始上传'
})

function formatBytes(value: number): string {
  if (value < 1024) return `${value} B`
  if (value < 1024 * 1024) return `${(value / 1024).toFixed(1)} KB`
  return `${(value / 1024 / 1024).toFixed(1)} MB`
}

function chooseFile(event: Event): void {
  const selected = (event.target as HTMLInputElement).files?.[0] ?? null
  file.value = selected
  contract.value = null
  completionPending.value = false
  completed.value = false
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
  const activeContract = contract.value
  if (!selected || uploading.value || props.disabled || completed.value) return
  if (!activeContract && !title.value.trim()) {
    errorMessage.value = '请输入视频标题。'
    return
  }
  uploading.value = true
  errorMessage.value = ''
  try {
    if (!completionPending.value) {
      progress.value = 0
      statusText.value = '正在初始化上传……'
      contract.value = await initializeUpload(props.courseId, {
        chapterId: props.chapterId,
        title: title.value.trim(),
        fileName: selected.name,
        sizeBytes: selected.size,
        contentType: selected.type,
      })
      const initialized = contract.value
      if (selected.size < initialized.minSizeBytes || selected.size > initialized.maxSizeBytes) {
        throw new MediaUploadError('UPLOAD_SIZE_INVALID', '文件大小不在允许范围内。')
      }
      statusText.value = '正在上传到对象存储……'
      await uploadToMinio(initialized, selected, (event) => {
        progress.value = event.total ? Math.round((event.loaded / event.total) * 100) : 0
      })
      progress.value = 100
      completionPending.value = true
    } else if (!activeContract) {
      throw new MediaUploadError('INVALID_RESPONSE', '上传合同缺失，请重新选择文件。')
    }

    const pendingContract = contract.value
    if (!pendingContract) throw new MediaUploadError('INVALID_RESPONSE', '上传合同缺失，请重新选择文件。')
    statusText.value = completionPending.value && progress.value === 100
      ? '文件已直传成功，正在确认处理……'
      : '上传完成，正在确认处理……'
    const result = await completeUpload(
      props.courseId,
      pendingContract.videoId,
      pendingContract.uploadId,
    )
    progress.value = 100
    completionPending.value = false
    completed.value = true
    // 清空 input.value，否则再次选择同一文件不会触发 change，无法直接重传。
    if (fileInput.value) fileInput.value.value = ''
    statusText.value = '上传已确认，视频进入异步处理。'
    emit('complete', result)
  } catch (error) {
    const display =
      error instanceof MediaUploadError
        ? { code: error.code, message: error.message }
        : describeManagementError(error)
    if (completionPending.value && contract.value) {
      errorMessage.value = `${display.message} 文件已直传成功，请重试确认；不会重新初始化或重复占用配额。`
      statusText.value = '文件已直传成功，但确认失败；请重试确认上传。'
    } else {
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
                  : display.code === 'UPLOAD_REJECTED'
                    ? '对象存储拒绝了本次上传，请重新上传；若持续失败请联系管理员。'
                    : display.message
      statusText.value = '上传失败，请重试。'
      contract.value = null
      completionPending.value = false
    }
  } finally {
    uploading.value = false
  }
}
</script>

<template>
  <section class="upload-panel" aria-labelledby="upload-title">
    <div class="upload-heading">
      <span class="upload-icon" aria-hidden="true">
        <svg viewBox="0 0 24 24" fill="none">
          <path d="M12 16V4m0 0L7.5 8.5M12 4l4.5 4.5M5 14v4.5A1.5 1.5 0 0 0 6.5 20h11a1.5 1.5 0 0 0 1.5-1.5V14" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round" />
        </svg>
      </span>
      <div>
        <h3 id="upload-title">上传视频</h3>
        <p>文件将由服务端签名后单次直传至私有 Silo 对象存储，平台不会暴露长期密钥。</p>
      </div>
    </div>

    <div class="file-field">
      <label for="video-file">选择 MP4 文件</label>
      <input
        id="video-file"
        ref="fileInput"
        type="file"
        accept="video/mp4"
        :disabled="disabled || uploading || completionPending"
        @change="chooseFile"
      />
    </div>

    <div class="title-field">
      <label for="video-title">视频标题</label>
      <el-input
        id="video-title"
        v-model="title"
        name="videoTitle"
        maxlength="100"
        placeholder="请输入视频标题"
        :disabled="disabled || uploading || completionPending"
      />
    </div>

    <p class="status" role="status" aria-live="polite">{{ statusText }}</p>
    <p v-if="errorMessage" class="error" role="alert" aria-live="assertive">{{ errorMessage }}</p>
    <el-progress
      v-if="uploading || progress === 100"
      :percentage="progress"
      :status="errorMessage ? 'exception' : undefined"
      :stroke-width="8"
    />

    <div class="upload-actions">
      <el-button
        class="primary"
        type="primary"
        native-type="button"
        :loading="uploading"
        :disabled="!canSubmit"
        @click="submit"
      >
        {{ submitLabel }}
      </el-button>
      <p v-if="contract" class="quota">
        已用 {{ formatBytes(contract.usedBytes) }} / 配额 {{ formatBytes(contract.quotaBytes) }}
      </p>
    </div>
    <p class="hint">仅支持单次 POST 上传，不支持分片、断点续传或 PUT。</p>
  </section>
</template>

<style scoped>
.upload-panel {
  display: grid;
  gap: 14px;
  padding: 18px;
  border: 1px solid var(--elp-border, #e5eaf2);
  border-radius: 14px;
  background: var(--elp-surface-soft, #f8fafc);
}

.upload-heading {
  display: flex;
  align-items: flex-start;
  gap: 11px;
}

.upload-icon {
  display: grid;
  flex: 0 0 auto;
  width: 36px;
  height: 36px;
  place-items: center;
  border-radius: 10px;
  background: #dbeafe;
  color: var(--elp-primary, #2563eb);
}

.upload-icon svg {
  width: 20px;
  height: 20px;
}

.upload-heading h3 {
  margin: 0;
  color: var(--elp-navy, #101d3f);
  font-size: 15px;
}

.upload-heading p {
  margin: 4px 0 0;
  color: var(--elp-muted, #64748b);
  font-size: 11px;
  line-height: 1.6;
}

.file-field,
.title-field {
  display: grid;
  gap: 7px;
}

.file-field label,
.title-field label {
  color: #334155;
  font-size: 12px;
  font-weight: 600;
}

.file-field input {
  width: 100%;
  padding: 9px 10px;
  border: 1px solid var(--elp-border, #e5eaf2);
  border-radius: 10px;
  background: var(--elp-surface, #fff);
  color: var(--elp-muted, #64748b);
  font-size: 12px;
}

.file-field input::file-selector-button {
  margin-right: 10px;
  padding: 6px 10px;
  border: 0;
  border-radius: 7px;
  background: #dbeafe;
  color: var(--elp-primary-dark, #1d4ed8);
  font-weight: 600;
  cursor: pointer;
}

.status,
.hint,
.quota {
  margin: 0;
  color: var(--elp-muted, #64748b);
  font-size: 12px;
  line-height: 1.6;
}

.error {
  margin: 0;
  padding: 9px 11px;
  border: 1px solid #fecaca;
  border-radius: 9px;
  background: #fef2f2;
  color: #b91c1c;
  font-size: 12px;
  line-height: 1.6;
}

.upload-actions {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
}

.primary {
  border-radius: 10px;
}

.hint {
  padding-top: 10px;
  border-top: 1px solid var(--elp-border, #e5eaf2);
  font-size: 11px;
}
</style>
