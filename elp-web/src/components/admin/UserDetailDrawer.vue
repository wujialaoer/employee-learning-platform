<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { useRouter } from 'vue-router'

import {
  assignManagedUserRoles,
  getManagedUser,
  getManagedUserOperationLogs,
  newPasswordResetKey,
  resetManagedUserPassword,
  updateManagedUser,
  updateManagedUserStatus,
  type ManagedRole,
  type ManagedUserDetail,
  type RoleCode,
  type UserOperationLog,
} from '@/api/admin/users'
import { ApiError } from '@/api/client'
import type { AccountStatus } from '@/api/auth/types'
import { isSessionLost } from '@/api/auth/auth'
import { loginLocation } from '@/api/auth/redirect'
import { permissionLabel } from '@/router/modules/permissions'
import { useUserStore } from '@/stores/user'

const props = defineProps<{
  modelValue: boolean
  userId: string
  roles: ManagedRole[]
}>()
const emit = defineEmits<{
  'update:modelValue': [value: boolean]
  changed: []
}>()

type DialogMode = 'profile' | 'roles' | 'status' | 'password'

const router = useRouter()
const userStore = useUserStore()
const user = ref<ManagedUserDetail | null>(null)
const logs = ref<{ items: UserOperationLog[]; total: number; page: number; pageSize: number; totalPages: number } | null>(null)
const loading = ref(false)
const logsLoading = ref(false)
const errorMessage = ref('')
const logsError = ref('')
const statusText = ref('正在加载用户详情……')
const logPage = ref(1)
const logPageSize = ref(10)
const dialogMode = ref<DialogMode | null>(null)
const submitting = ref(false)
const dialogError = ref('')
const displayName = ref('')
const roleCodes = ref<RoleCode[]>([])
const targetStatus = ref<AccountStatus>('DISABLED')
const statusReason = ref('')
const temporaryPassword = ref('')
const confirmPassword = ref('')
const confirmed = ref(false)
const passwordResetKey = ref('')

const actionLabels: Record<string, string> = {
  USER_CREATE: '新增用户',
  USER_PROFILE_UPDATE: '修改资料',
  USER_ROLE_UPDATE: '角色变更',
  USER_DISABLE: '停用账号',
  USER_ENABLE: '启用账号',
  USER_PASSWORD_RESET: '重置密码',
}
const dialogTitles: Record<DialogMode, string> = {
  profile: '编辑显示名称',
  roles: '分配角色',
  status: '变更账号状态',
  password: '重置密码',
}
const submitLabels: Record<DialogMode, string> = {
  profile: '保存显示名称',
  roles: '确认分配角色',
  status: '确认变更状态',
  password: '确认重置密码',
}
const isCurrentUser = computed(() => user.value?.id === userStore.user?.id)
const confirmationText = computed(() => {
  if (dialogMode.value === 'roles') {
    return '我确认以所选角色完整替换该用户角色，并理解其旧会话将立即失效。'
  }
  if (dialogMode.value === 'status') {
    return user.value?.status === 'ENABLED'
      ? '我确认停用该账号；其全部会话将立即失效，历史业务数据保留。'
      : '我确认启用该账号；不会自动清除强制改密标记。'
  }
  if (dialogMode.value === 'password') {
    return '我确认重置该账号密码；旧密码与全部会话将立即失效，页面不会回显新密码。'
  }
  return ''
})

function clearPasswords(): void {
  temporaryPassword.value = ''
  confirmPassword.value = ''
  passwordResetKey.value = ''
}

function clearDialogFields(): void {
  displayName.value = ''
  roleCodes.value = []
  statusReason.value = ''
  confirmed.value = false
  dialogError.value = ''
  clearPasswords()
}

function closeDrawer(): void {
  if (submitting.value) return
  dialogMode.value = null
  clearDialogFields()
  emit('update:modelValue', false)
}

function handleDrawerModel(value: boolean): void {
  if (!value) closeDrawer()
}

async function redirectForSessionLoss(): Promise<void> {
  userStore.clearSession()
  await router.replace(loginLocation('/admin/users'))
}

async function loadUser(preserveFeedback = false): Promise<void> {
  if (!props.modelValue || !props.userId || loading.value) return
  loading.value = true
  if (!preserveFeedback) {
    user.value = null
    errorMessage.value = ''
    statusText.value = '正在加载用户详情……'
  }
  try {
    user.value = await getManagedUser(props.userId)
    if (!preserveFeedback) statusText.value = '用户详情已加载；写操作按当前版本再次校验。'
  } catch (error) {
    if (isSessionLost(error)) {
      await redirectForSessionLoss()
      return
    }
    if (error instanceof ApiError && error.code === 'FORBIDDEN') {
      await router.replace('/403')
      return
    }
    if (error instanceof ApiError && error.code === 'NOT_FOUND') {
      await router.replace('/404')
      return
    }
    errorMessage.value = '用户详情加载失败，请稍后重试。'
    statusText.value = '用户详情加载失败，请重试。'
  } finally {
    loading.value = false
  }
}

async function loadLogs(preserveFeedback = false): Promise<void> {
  if (!props.modelValue || !props.userId || logsLoading.value) return
  logsLoading.value = true
  if (!preserveFeedback) {
    logs.value = null
    logsError.value = ''
  }
  try {
    logs.value = await getManagedUserOperationLogs(props.userId, {
      page: logPage.value,
      pageSize: logPageSize.value,
    })
  } catch (error) {
    if (isSessionLost(error)) {
      await redirectForSessionLoss()
      return
    }
    logsError.value = '操作记录加载失败，请稍后重试。'
  } finally {
    logsLoading.value = false
  }
}

function openDialog(mode: DialogMode): void {
  const current = user.value
  if (!current || loading.value || submitting.value) return
  if (mode === 'status' && current.status === 'ENABLED' && isCurrentUser.value) return
  clearDialogFields()
  displayName.value = current.displayName
  roleCodes.value = current.roles.map((role) => role.code)
  targetStatus.value = current.status === 'ENABLED' ? 'DISABLED' : 'ENABLED'
  if (mode === 'password') passwordResetKey.value = newPasswordResetKey()
  dialogMode.value = mode
}

function closeDialog(): void {
  if (submitting.value) return
  dialogMode.value = null
  clearDialogFields()
}

function handleDialogModel(value: boolean): void {
  if (!value) closeDialog()
}

function validateDialog(): string {
  if (dialogMode.value === 'profile') {
    const value = displayName.value.trim()
    if (!value || value.length > 64) return '显示名称长度必须为 1～64 个字符。'
  }
  if (dialogMode.value === 'roles') {
    if (roleCodes.value.length === 0) return '请至少分配一个角色。'
    if (roleCodes.value.some((code) => !props.roles.some((role) => role.code === code))) {
      return '所选角色无效，请刷新后重新选择。'
    }
  }
  if (dialogMode.value === 'status' && targetStatus.value === 'DISABLED' && isCurrentUser.value) {
    return '管理员不能停用当前登录账号。'
  }
  if (dialogMode.value === 'password') {
    const value = temporaryPassword.value
    if (value.length < 8 || value.length > 64) return '临时密码长度必须为 8～64 位。'
    if (!/[A-Za-z]/.test(value)) return '临时密码必须至少包含一个字母。'
    if (!/[0-9]/.test(value)) return '临时密码必须至少包含一个数字。'
    if (value !== confirmPassword.value) return '两次输入的临时密码不一致。'
  }
  if (dialogMode.value !== 'profile' && !confirmed.value) return '请确认本次高风险操作。'
  return ''
}

function describeValidationError(error: ApiError): string {
  const field = error.errors?.[0]?.field
  if (field === 'displayName') return '显示名称长度必须为 1～64 个字符。'
  if (field === 'roleCodes') return '请至少选择一个有效角色，且不能重复。'
  if (field === 'temporaryPassword') return '临时密码需为 8～64 位，且至少包含字母和数字。'
  if (field === 'reason') return '操作原因不能超过 1000 个字符。'
  return '请求参数校验失败，请检查后重试。'
}

async function reloadAfterWrite(): Promise<void> {
  emit('changed')
  logPage.value = 1
  logs.value = null
  await Promise.all([loadUser(true), loadLogs(true)])
}

async function submitDialog(): Promise<void> {
  const current = user.value
  const mode = dialogMode.value
  if (!current || !mode || submitting.value) return
  const validationMessage = validateDialog()
  if (validationMessage) {
    dialogError.value = validationMessage
    return
  }

  const userId = current.id
  const version = current.version
  const password = temporaryPassword.value
  const key = passwordResetKey.value
  const reason = statusReason.value.trim()
  submitting.value = true
  dialogError.value = ''
  statusText.value = `正在${submitLabels[mode]}……`
  try {
    if (mode === 'profile') {
      await updateManagedUser(userId, { displayName: displayName.value.trim(), version })
    } else if (mode === 'roles') {
      await assignManagedUserRoles(userId, { roleCodes: [...roleCodes.value], version })
    } else if (mode === 'status') {
      await updateManagedUserStatus(userId, {
        status: targetStatus.value,
        version,
        ...(reason ? { reason } : {}),
      })
    } else {
      if (!key) throw new ApiError('重置请求标识缺失', 'INVALID_REQUEST')
      await resetManagedUserPassword(userId, { temporaryPassword: password }, key)
    }

    dialogMode.value = null
    clearDialogFields()
    if ((mode === 'roles' || mode === 'password') && userId === userStore.user?.id) {
      statusText.value = '当前账号会话已失效，请重新登录。'
      await redirectForSessionLoss()
      return
    }
    statusText.value = mode === 'password'
      ? '密码已重置；目标账号必须修改密码，新密码未在页面回显。'
      : `${submitLabels[mode]}已生效。`
    await reloadAfterWrite()
  } catch (error) {
    if (isSessionLost(error)) {
      dialogMode.value = null
      await redirectForSessionLoss()
      return
    }
    if (error instanceof ApiError && (error.code === 'VERSION_CONFLICT' || error.code === 'INVALID_STATE_TRANSITION')) {
      dialogMode.value = null
      statusText.value = error.code === 'VERSION_CONFLICT'
        ? '数据已被他人修改，已刷新详情，请重新确认。'
        : '账号状态或管理约束已变化，已刷新详情，请重新确认。'
      await reloadAfterWrite()
      return
    }
    if (error instanceof ApiError && error.code === 'IDEMPOTENCY_CONFLICT') {
      dialogMode.value = null
      statusText.value = '重置请求标识冲突，已刷新详情，请重新确认。'
      await reloadAfterWrite()
      return
    }
    if (error instanceof ApiError && error.code === 'FORBIDDEN') {
      dialogMode.value = null
      await router.replace('/403')
      return
    }
    if (error instanceof ApiError && error.code === 'NOT_FOUND') {
      dialogMode.value = null
      await router.replace('/404')
      return
    }
    if (error instanceof ApiError && (error.code === 'VALIDATION_ERROR' || error.code === 'INVALID_REQUEST')) {
      dialogError.value = describeValidationError(error)
      statusText.value = '操作未完成，请检查输入后重新确认。'
      return
    }
    dialogMode.value = null
    statusText.value = '操作失败，未自动重试；请刷新并重新确认。'
    errorMessage.value = '账号操作失败，请稍后重试。'
  } finally {
    clearPasswords()
    // 对话框保持打开（校验失败分支）时重新生成幂等键，否则重试必报
    // “重置请求标识缺失”死循环（D-045 M15）；对话框关闭路径由 @closed 清理。
    if (dialogMode.value === 'password') passwordResetKey.value = newPasswordResetKey()
    confirmed.value = false
    submitting.value = false
  }
}

function changeLogPage(value: number): void {
  logPage.value = value
  void loadLogs(true)
}

function formatTime(value: string | null): string {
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

function formatLogDetail(detail: Record<string, unknown>): string {
  return JSON.stringify(detail, null, 2)
}

watch(
  () => [props.modelValue, props.userId],
  () => {
    if (!props.modelValue || !props.userId) return
    user.value = null
    logs.value = null
    logPage.value = 1
    dialogMode.value = null
    clearDialogFields()
    errorMessage.value = ''
    logsError.value = ''
    void loadUser()
    void loadLogs()
  },
  { immediate: true },
)
</script>

<template>
  <el-drawer
    :model-value="modelValue"
    title="用户详情"
    :size="'min(560px, 94vw)'"
    modal-class="elp-transparent-modal"
    :close-on-click-modal="true"
    :close-on-press-escape="false"
    :show-close="!submitting"
    @update:model-value="handleDrawerModel"
  >
    <div class="detail-stack">
      <p class="status" role="status" aria-live="polite">{{ statusText }}</p>
      <el-alert v-if="errorMessage" type="error" :closable="false" show-icon title="详情加载失败" :description="errorMessage" />
      <el-skeleton v-if="loading && !user" :rows="8" animated />

      <template v-if="user">
        <el-descriptions border :column="2">
          <el-descriptions-item label="账号">{{ user.username }}</el-descriptions-item>
          <el-descriptions-item label="显示名称">{{ user.displayName }}</el-descriptions-item>
          <el-descriptions-item label="账号状态">
            <el-tag :type="user.status === 'ENABLED' ? 'success' : 'danger'" size="small">
              {{ user.status === 'ENABLED' ? '启用' : '停用' }}
            </el-tag>
          </el-descriptions-item>
          <el-descriptions-item label="必须改密">
            <el-tag :type="user.mustChangePassword ? 'warning' : 'info'" size="small">
              {{ user.mustChangePassword ? '是' : '否' }}
            </el-tag>
          </el-descriptions-item>
          <el-descriptions-item label="角色">
            <el-tag v-for="role in user.roles" :key="role.code" size="small" class="tag">{{ role.name }}</el-tag>
          </el-descriptions-item>
          <el-descriptions-item label="版本">{{ user.version }}</el-descriptions-item>
          <el-descriptions-item label="创建时间">{{ formatTime(user.createdAt) }}</el-descriptions-item>
          <el-descriptions-item label="最近登录">{{ formatTime(user.lastLoginAt) }}</el-descriptions-item>
          <el-descriptions-item label="用户 ID" :span="2">{{ user.id }}</el-descriptions-item>
        </el-descriptions>

        <el-card>
          <template #header>权限并集（只读）</template>
          <div class="tag-list">
            <el-tag v-for="permission in user.permissions" :key="permission" type="info" size="small">{{ permissionLabel(permission) }}</el-tag>
            <span v-if="user.permissions.length === 0" class="muted">暂无权限</span>
          </div>
        </el-card>

        <el-card>
          <template #header>账号操作</template>
          <div class="actions">
            <el-button :disabled="submitting || loading" @click="openDialog('profile')">编辑显示名称</el-button>
            <el-button :disabled="submitting || loading || roles.length === 0" @click="openDialog('roles')">分配角色</el-button>
            <el-button
              v-if="user.status === 'ENABLED'"
              type="danger"
              :disabled="submitting || loading || isCurrentUser"
              :title="isCurrentUser ? '管理员不能停用当前登录账号' : undefined"
              @click="openDialog('status')"
            >停用账号</el-button>
            <el-button v-else type="success" :disabled="submitting || loading" @click="openDialog('status')">启用账号</el-button>
            <el-button type="danger" :disabled="submitting || loading" @click="openDialog('password')">重置密码</el-button>
          </div>
          <p v-if="isCurrentUser && user.status === 'ENABLED'" class="muted">不能停用当前登录账号。</p>
          <p class="muted">角色变更、启停账号和重置密码均需再次确认；不提供删除账号入口。</p>
        </el-card>

        <el-card>
          <template #header>操作记录（只读）</template>
          <p v-if="logsError" class="error" role="alert">{{ logsError }}</p>
          <p v-if="logsLoading" class="muted" role="status">正在加载操作记录……</p>
          <el-empty v-else-if="logs && logs.items.length === 0" description="暂无操作记录" />
          <el-table v-else-if="logs" :data="logs.items" stripe v-loading="logsLoading">
            <el-table-column label="动作" width="120">
              <template #default="{ row }">{{ actionLabels[row.action] ?? row.action }}</template>
            </el-table-column>
            <el-table-column prop="operator.displayName" label="操作人" min-width="120" />
            <el-table-column label="时间" min-width="170">
              <template #default="{ row }">{{ formatTime(row.createdAt) }}</template>
            </el-table-column>
            <el-table-column label="详情" min-width="280">
              <template #default="{ row }"><pre class="log-detail">{{ formatLogDetail(row.detail) }}</pre></template>
            </el-table-column>
          </el-table>
          <el-pagination
            v-if="logs && logs.total > 0"
            :current-page="logPage"
            :page-size="logPageSize"
            :total="logs.total"
            layout="prev, pager, next, total"
            @current-change="changeLogPage"
          />
        </el-card>
      </template>
    </div>

    <el-dialog
      :model-value="dialogMode !== null"
      :title="dialogMode ? dialogTitles[dialogMode] : ''"
      width="min(560px, 94vw)"
      :close-on-click-modal="false"
      :close-on-press-escape="false"
      :show-close="!submitting"
      @update:model-value="handleDialogModel"
      @closed="clearPasswords"
    >
      <el-form v-if="user" label-position="top" @submit.prevent="submitDialog">
        <p class="muted">账号：{{ user.username }} · 当前版本：{{ user.version }}</p>
        <el-form-item v-if="dialogMode === 'profile'" label="显示名称">
          <el-input v-model="displayName" maxlength="64" show-word-limit autocomplete="off" />
        </el-form-item>
        <template v-else-if="dialogMode === 'roles'">
          <el-form-item label="角色（完整角色集合，可多选）">
            <el-checkbox-group v-model="roleCodes">
              <el-checkbox v-for="role in roles" :key="role.code" :value="role.code">{{ role.name }}</el-checkbox>
            </el-checkbox-group>
          </el-form-item>
          <p class="muted">权限取角色并集；保存后该用户旧会话立即失效。</p>
        </template>
        <template v-else-if="dialogMode === 'status'">
          <el-alert
            :type="targetStatus === 'DISABLED' ? 'warning' : 'info'"
            :closable="false"
            show-icon
            :title="targetStatus === 'DISABLED' ? '停用后立即撤销该用户全部会话' : '启用不会自动清除强制改密标记'"
          />
          <el-form-item label="操作原因（选填）">
            <el-input v-model="statusReason" type="textarea" maxlength="1000" show-word-limit :rows="3" />
          </el-form-item>
        </template>
        <template v-else-if="dialogMode === 'password'">
          <el-form-item label="新临时密码">
            <el-input v-model="temporaryPassword" type="password" autocomplete="new-password" minlength="8" maxlength="64" />
          </el-form-item>
          <el-form-item label="确认新临时密码">
            <el-input v-model="confirmPassword" type="password" autocomplete="new-password" minlength="8" maxlength="64" />
          </el-form-item>
          <p class="muted">密码仅提交本次请求，不写入日志、不回显；目标账号下次登录必须改密。</p>
        </template>
        <el-checkbox v-if="dialogMode !== 'profile'" v-model="confirmed" class="confirmation">
          {{ confirmationText }}
        </el-checkbox>
        <p v-if="dialogError" class="error" role="alert">{{ dialogError }}</p>
      </el-form>
      <template #footer>
        <el-button :disabled="submitting" @click="closeDialog">取消</el-button>
        <el-button
          :type="dialogMode === 'status' && user?.status === 'ENABLED' ? 'danger' : dialogMode === 'status' ? 'success' : dialogMode === 'password' ? 'danger' : 'primary'"
          :loading="submitting"
          @click="submitDialog"
        >{{ dialogMode ? submitLabels[dialogMode] : '确认' }}</el-button>
      </template>
    </el-dialog>
  </el-drawer>
</template>

<style scoped>
.detail-stack {
  display: grid;
  gap: 18px;
}

.status,
.muted {
  margin: 0;
  color: var(--elp-muted, #64748b);
  font-size: 12px;
  line-height: 1.65;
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

.tag {
  margin-right: 6px;
}

.tag-list {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
}

.actions {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 8px;
}

.actions :deep(.el-button + .el-button) {
  margin-left: 0;
}

.confirmation {
  margin-top: 16px;
}

.log-detail {
  margin: 0;
  overflow-wrap: anywhere;
  font: inherit;
  font-size: 12px;
  line-height: 1.65;
  white-space: pre-wrap;
}

.detail-stack :deep(.el-card) {
  border-radius: var(--elp-radius);
  box-shadow: none;
}

.detail-stack :deep(.el-card__header) {
  padding: 14px 20px;
  border-bottom: 1px solid var(--elp-hairline);
  background: #fff;
  font-size: 15px;
  font-weight: 600;
}

.detail-stack :deep(.el-card__body) {
  padding: 16px 20px;
}

.detail-stack :deep(.el-table) {
  overflow: hidden;
}

.detail-stack :deep(.el-table .el-table__cell) {
  padding: 8px 10px;
  font-size: 12px;
}

.detail-stack :deep(.el-pagination) {
  justify-content: flex-end;
  flex-wrap: wrap;
  gap: 6px;
  margin-top: 14px;
}
</style>
