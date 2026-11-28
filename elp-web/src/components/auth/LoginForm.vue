<script setup lang="ts">
import { nextTick, onMounted, reactive, ref, watch } from 'vue'

import {
  USERNAME_MAX_LENGTH,
  describeAuthError,
  fetchCsrfToken,
  firstFieldError,
  isCsrfFailure,
  login,
  validateLoginInput,
  type LoginFieldErrors,
} from '@/api/auth/auth'
import type { LoginResult } from '@/api/auth/types'
import { useUserStore } from '@/stores/user'

const emit = defineEmits<{ success: [result: LoginResult] }>()

interface FocusableField {
  focus: () => void
}

const userStore = useUserStore()

const form = reactive({ username: '', password: '' })
const errors = ref<LoginFieldErrors>({})
const submitting = ref(false)
const attempted = ref(false)
const passwordVisible = ref(false)
const statusText = ref('请输入账号和密码后登录。')
const failureMessage = ref('')
const failureCode = ref('')

const usernameField = ref<FocusableField | null>(null)
const passwordField = ref<FocusableField | null>(null)

watch(form, () => {
  if (attempted.value) errors.value = validateLoginInput(form)
})

/**
 * 取得预登录 CSRF Token 并写入内存。已存在会话时不能调用：
 * 登录后的写请求必须使用会话绑定的 Token，预登录 Token 会破坏已有会话。
 */
async function ensurePreLoginCsrf(): Promise<void> {
  if (userStore.isAuthenticated) return
  try {
    await fetchCsrfToken(userStore)
  } catch (error) {
    const display = describeAuthError(error)
    failureCode.value = display.code
    failureMessage.value = display.message
    statusText.value = '安全校验令牌获取失败，暂时无法提交登录，请稍后重试。'
  }
}

onMounted(() => {
  void ensurePreLoginCsrf()
})

function focusField(field: string): void {
  void nextTick(() => {
    const target = field === 'password' ? passwordField.value : usernameField.value
    target?.focus()
  })
}

function applyServerFieldError(field: string | undefined, message: string): void {
  const next: LoginFieldErrors = { ...errors.value }
  if (field === 'username') {
    next.username = message
  } else if (field === 'password') {
    next.password = message
  }
  errors.value = next
  if (field === 'username' || field === 'password') focusField(field)
}

async function submit(): Promise<void> {
  if (submitting.value) return

  attempted.value = true
  const validationErrors = validateLoginInput(form)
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
  statusText.value = '正在登录，请稍候……'
  try {
    await ensurePreLoginCsrf()
    const result = await login({ username: form.username, password: form.password }, userStore)
    statusText.value = '登录成功，正在进入目标页面。'
    emit('success', result)
  } catch (error) {
    const display = describeAuthError(error)
    failureCode.value = display.code
    failureMessage.value = display.message
    applyServerFieldError(display.field, display.message)
    if (isCsrfFailure(error)) {
      // CSRF 失效只刷新内存令牌并提示用户重新提交，登录写请求不自动重放。
      await ensurePreLoginCsrf()
      statusText.value = '安全校验已刷新，请确认账号和密码后重新提交登录。'
    } else {
      statusText.value = '登录失败，请根据提示调整后重新提交。'
    }
  } finally {
    submitting.value = false
  }
}
</script>

<template>
  <section class="auth-form" aria-labelledby="login-form-title">
    <h2 id="login-form-title">账号登录</h2>
    <p class="form-hint">使用企业分配的账号登录，平台不提供注册或自助找回密码。</p>

    <p class="form-status" role="status" aria-live="polite">{{ statusText }}</p>

    <p v-if="failureMessage" class="form-error" role="alert" aria-live="assertive">
      {{ failureMessage }}
      <span class="error-code">（{{ failureCode }}）</span>
    </p>

    <el-form class="login-fields" label-position="top" @submit.prevent="submit">
      <el-form-item :error="errors.username">
        <template #label>
          <span class="field-label">
            账号
            <span class="field-hint">（长度 3～50 个字符，由企业统一分配）</span>
          </span>
        </template>
        <el-input
          id="login-username"
          ref="usernameField"
          v-model="form.username"
          name="username"
          autocomplete="username"
          :maxlength="USERNAME_MAX_LENGTH"
          placeholder="请输入账号"
          :disabled="submitting"
        />
      </el-form-item>

      <el-form-item :error="errors.password">
        <template #label>
          <span class="field-label">
            密码
            <span class="field-hint">（首次登录请使用管理员分配的初始密码）</span>
          </span>
        </template>
        <div class="password-row">
          <el-input
            id="login-password"
            ref="passwordField"
            v-model="form.password"
            name="password"
            autocomplete="current-password"
            :type="passwordVisible ? 'text' : 'password'"
            placeholder="请输入密码"
            :disabled="submitting"
          />
          <el-button
            link
            type="primary"
            class="password-toggle"
            :aria-pressed="passwordVisible ? 'true' : 'false'"
            aria-controls="login-password"
            :disabled="submitting"
            @click="passwordVisible = !passwordVisible"
          >
            {{ passwordVisible ? '隐藏密码' : '显示密码' }}
          </el-button>
        </div>
      </el-form-item>

      <el-form-item>
        <el-button type="primary" native-type="submit" :loading="submitting" :disabled="submitting">
          {{ submitting ? '正在登录' : '登录' }}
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

.login-fields :deep(.el-form-item) {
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
