<script setup lang="ts">
import { nextTick, reactive, ref, watch } from 'vue'

import {
  PASSWORD_MAX_LENGTH,
  changePassword,
  clearAuthMemory,
  describeAuthError,
  firstFieldError,
  isCsrfFailure,
  isSessionLost,
  validatePasswordChangeInput,
  type PasswordFieldErrors,
} from '@/api/auth/auth'
import type { PasswordChangeResult } from '@/api/auth/types'
import { useUserStore } from '@/stores/user'

const props = withDefaults(
  defineProps<{
    /** 强制改密（首次登录或密码被重置）还是用户主动改密。 */
    forced?: boolean
    /** 会话状态尚未恢复时禁止提交。 */
    canSubmit?: boolean
  }>(),
  { forced: false, canSubmit: true },
)

const emit = defineEmits<{
  success: [result: PasswordChangeResult]
  'session-invalid': []
}>()

interface FocusableField {
  focus: () => void
}

const userStore = useUserStore()

const form = reactive({ currentPassword: '', newPassword: '', confirmPassword: '' })
const errors = ref<PasswordFieldErrors>({})
const submitting = ref(false)
const attempted = ref(false)
const revealAll = ref(false)
const statusText = ref(
  props.forced ? '首次登录必须先修改初始密码，修改成功后会自动进入工作台。' : '修改密码后当前会话继续有效，其他设备需要重新登录。',
)
const failureMessage = ref('')
const failureCode = ref('')

const currentField = ref<FocusableField | null>(null)
const newField = ref<FocusableField | null>(null)
const confirmField = ref<FocusableField | null>(null)

watch(form, () => {
  if (attempted.value) errors.value = validatePasswordChangeInput(form)
})

function focusField(field: string): void {
  void nextTick(() => {
    if (field === 'currentPassword') currentField.value?.focus()
    else if (field === 'newPassword') newField.value?.focus()
    else if (field === 'confirmPassword') confirmField.value?.focus()
  })
}

function applyServerFieldError(field: string | undefined, message: string): void {
  const next: PasswordFieldErrors = { ...errors.value }
  if (field === 'currentPassword') {
    next.currentPassword = message
  } else if (field === 'newPassword') {
    next.newPassword = message
  }
  errors.value = next
  if (field === 'currentPassword' || field === 'newPassword') focusField(field)
}

async function submit(): Promise<void> {
  if (submitting.value || !props.canSubmit) return

  attempted.value = true
  const validationErrors = validatePasswordChangeInput(form)
  errors.value = validationErrors
  const firstInvalid = firstFieldError(validationErrors)
  if (firstInvalid) {
    const firstMessage = Object.values(validationErrors).find(
      (message) => typeof message === 'string' && message.length > 0,
    )
    statusText.value = `请先修正表单中的错误：${firstMessage ?? ''}`
    focusField(firstInvalid)
    return
  }

  submitting.value = true
  failureMessage.value = ''
  failureCode.value = ''
  statusText.value = '正在提交修改，请稍候……'
  try {
    const result = await changePassword(
      { currentPassword: form.currentPassword, newPassword: form.newPassword },
      userStore,
    )
    form.currentPassword = ''
    form.newPassword = ''
    form.confirmPassword = ''
    errors.value = {}
    statusText.value = '密码修改成功，正在进入目标页面。'
    emit('success', result)
  } catch (error) {
    const display = describeAuthError(error)
    failureCode.value = display.code
    failureMessage.value = display.message
    applyServerFieldError(display.field, display.message)
    if (isSessionLost(error)) {
      clearSessionState()
      statusText.value = '登录状态已失效，请重新登录后再修改密码。'
      emit('session-invalid')
    } else if (isCsrfFailure(error)) {
      // 已登录写请求不能再用预登录 Token 覆盖内存令牌，这里只清理并提示重新恢复会话。
      statusText.value = '安全校验已失效，请刷新页面恢复会话状态或重新登录后再次提交。'
    } else {
      statusText.value = '修改密码失败，请根据提示调整后重新提交。'
    }
  } finally {
    submitting.value = false
  }
}

function clearSessionState(): void {
  clearAuthMemory()
  userStore.clearSession()
}
</script>

<template>
  <section class="auth-form" aria-labelledby="change-password-title">
    <h2 id="change-password-title">{{ props.forced ? '首次登录：修改初始密码' : '修改密码' }}</h2>
    <p class="form-hint">
      新密码长度为 8～64 个字符，且至少包含一个字母和一个数字。密码只用于提交，不会显示在页面地址或日志中。
    </p>

    <p class="form-status" role="status" aria-live="polite">{{ statusText }}</p>

    <p v-if="failureMessage" class="form-error" role="alert" aria-live="assertive">
      {{ failureMessage }}
      <span class="error-code">（{{ failureCode }}）</span>
    </p>

    <el-form class="password-fields" label-position="top" @submit.prevent="submit">
      <el-form-item :error="errors.currentPassword">
        <template #label>
          <span class="field-label">
            当前密码
            <span class="field-hint">（登录使用的密码）</span>
          </span>
        </template>
        <div class="password-row">
          <el-input
            id="change-current-password"
            ref="currentField"
            v-model="form.currentPassword"
            name="current-password"
            autocomplete="current-password"
            :type="revealAll ? 'text' : 'password'"
            placeholder="请输入当前密码"
            :disabled="submitting || !props.canSubmit"
          />
          <el-button
            link
            type="primary"
            class="password-toggle"
            :aria-pressed="revealAll ? 'true' : 'false'"
            aria-controls="change-current-password change-new-password change-confirm-password"
            :disabled="submitting"
            @click="revealAll = !revealAll"
          >
            {{ revealAll ? '隐藏密码' : '显示密码' }}
          </el-button>
        </div>
      </el-form-item>

      <el-form-item :error="errors.newPassword">
        <template #label>
          <span class="field-label">
            新密码
            <span class="field-hint">（8～64 位，至少包含字母和数字）</span>
          </span>
        </template>
        <el-input
          id="change-new-password"
          ref="newField"
          v-model="form.newPassword"
          name="new-password"
          autocomplete="new-password"
          :type="revealAll ? 'text' : 'password'"
          :maxlength="PASSWORD_MAX_LENGTH"
          placeholder="8～64 个字符，至少包含字母和数字"
          :disabled="submitting || !props.canSubmit"
        />
      </el-form-item>

      <el-form-item :error="errors.confirmPassword">
        <template #label>
          <span class="field-label">
            确认新密码
            <span class="field-hint">（再次输入新密码）</span>
          </span>
        </template>
        <el-input
          id="change-confirm-password"
          ref="confirmField"
          v-model="form.confirmPassword"
          name="confirm-password"
          autocomplete="new-password"
          :type="revealAll ? 'text' : 'password'"
          :maxlength="PASSWORD_MAX_LENGTH"
          placeholder="请再次输入新密码"
          :disabled="submitting || !props.canSubmit"
        />
      </el-form-item>

      <el-form-item>
        <el-button
          type="primary"
          native-type="submit"
          :loading="submitting"
          :disabled="submitting || !props.canSubmit"
        >
          {{ submitting ? '正在提交' : '确认修改' }}
        </el-button>
      </el-form-item>
    </el-form>
  </section>
</template>

<style scoped>
.auth-form {
  display: grid;
  gap: 12px;
}

.form-hint {
  margin: 0;
  color: #6b7280;
  font-size: 14px;
}

.form-status {
  margin: 0;
  min-height: 22px;
  color: #374151;
  font-size: 14px;
}

.form-error {
  margin: 0;
  padding: 8px 12px;
  border: 1px solid #fca5a5;
  border-radius: 6px;
  background: #fef2f2;
  color: #b91c1c;
  font-size: 14px;
}

.error-code {
  color: #6b7280;
}

.password-fields :deep(.el-form-item) {
  margin-bottom: 18px;
}

.field-label {
  display: flex;
  flex-wrap: wrap;
  align-items: baseline;
  gap: 4px;
  font-weight: 600;
}

.field-hint {
  color: #6b7280;
  font-size: 12px;
  font-weight: 400;
}

.password-row {
  display: flex;
  align-items: center;
  gap: 8px;
  width: 100%;
}

.password-row .el-input {
  flex: 1 1 auto;
}

.password-toggle {
  flex: 0 0 auto;
  white-space: nowrap;
}
</style>
