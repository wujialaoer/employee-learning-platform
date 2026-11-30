<script setup lang="ts">
import { onMounted, reactive, ref } from 'vue'
import { useRouter } from 'vue-router'

import {
  createManagedUser,
  getManagedRoles,
  getManagedUsers,
  type ManagedRole,
  type ManagedUserListData,
  type RoleCode,
} from '@/api/admin/users'
import { ApiError } from '@/api/client'
import { isSessionLost } from '@/api/auth/auth'
import { loginLocation } from '@/api/auth/redirect'
import UserDetailDrawer from '@/components/admin/UserDetailDrawer.vue'
import { useUserStore } from '@/stores/user'

const router = useRouter()
const userStore = useUserStore()
const users = ref<ManagedUserListData | null>(null)
const roles = ref<ManagedRole[]>([])
const loading = ref(false)
const rolesLoading = ref(false)
const errorMessage = ref('')
const rolesError = ref('')
const statusText = ref('正在加载用户……')
const filters = reactive<{ keyword: string; roleCode: '' | RoleCode; status: '' | 'ENABLED' | 'DISABLED' }>({
  keyword: '',
  roleCode: '',
  status: '',
})
const page = ref(1)
const pageSize = ref(20)
const selectedUserId = ref('')
const createDialogOpen = ref(false)
const creating = ref(false)
const createError = ref('')
const createForm = reactive({
  username: '',
  displayName: '',
  roleCodes: [] as RoleCode[],
  temporaryPassword: '',
  confirmPassword: '',
})

const statusLabels = { ENABLED: '启用', DISABLED: '停用' } as const

async function loadUsers(preserveFeedback = false): Promise<void> {
  if (loading.value) return
  loading.value = true
  if (!preserveFeedback) {
    errorMessage.value = ''
    statusText.value = '正在加载用户……'
  }
  try {
    users.value = await getManagedUsers({
      keyword: filters.keyword.trim() || undefined,
      roleCode: filters.roleCode || undefined,
      status: filters.status || undefined,
      page: page.value,
      pageSize: pageSize.value,
    })
    if (!preserveFeedback) statusText.value = `共 ${users.value.total} 个用户。`
  } catch (error) {
    if (isSessionLost(error)) {
      userStore.clearSession()
      await router.replace(loginLocation('/admin/users'))
      return
    }
    if (error instanceof ApiError && error.code === 'FORBIDDEN') {
      await router.replace('/403')
      return
    }
    errorMessage.value = '用户列表加载失败，请稍后重试。'
    statusText.value = '用户列表加载失败，请重试。'
  } finally {
    loading.value = false
  }
}

async function loadRoles(): Promise<void> {
  rolesLoading.value = true
  rolesError.value = ''
  try {
    roles.value = await getManagedRoles()
  } catch (error) {
    if (isSessionLost(error)) {
      userStore.clearSession()
      await router.replace(loginLocation('/admin/users'))
      return
    }
    rolesError.value = '角色列表加载失败，请刷新后重试。'
  } finally {
    rolesLoading.value = false
  }
}

function applyFilters(): void {
  page.value = 1
  void loadUsers()
}

function resetFilters(): void {
  Object.assign(filters, { keyword: '', roleCode: '', status: '' })
  page.value = 1
  void loadUsers()
}

function changePage(value: number): void {
  page.value = value
  void loadUsers()
}

function changePageSize(value: number): void {
  pageSize.value = value
  page.value = 1
  void loadUsers()
}

function clearCreatePasswords(): void {
  createForm.temporaryPassword = ''
  createForm.confirmPassword = ''
}

function openCreate(): void {
  Object.assign(createForm, {
    username: '',
    displayName: '',
    roleCodes: [] as RoleCode[],
    temporaryPassword: '',
    confirmPassword: '',
  })
  createError.value = ''
  createDialogOpen.value = true
}

function closeCreate(): void {
  if (creating.value) return
  clearCreatePasswords()
  createDialogOpen.value = false
}

function validateCreate(): string {
  const username = createForm.username.trim()
  const displayName = createForm.displayName.trim()
  const password = createForm.temporaryPassword
  if (username.length < 3 || username.length > 50) return '账号长度必须为 3～50 个字符。'
  if (!displayName || displayName.length > 64) return '显示名称长度必须为 1～64 个字符。'
  if (createForm.roleCodes.length === 0) return '请至少分配一个角色。'
  if (password.length < 8 || password.length > 64) return '临时密码长度必须为 8～64 位。'
  if (!/[A-Za-z]/.test(password)) return '临时密码必须至少包含一个字母。'
  if (!/[0-9]/.test(password)) return '临时密码必须至少包含一个数字。'
  if (password !== createForm.confirmPassword) return '两次输入的临时密码不一致。'
  return ''
}

function describeCreateError(error: unknown): string {
  if (!(error instanceof ApiError)) return '用户创建失败，请稍后重试。'
  if (error.code === 'VALIDATION_ERROR' || error.code === 'INVALID_REQUEST') {
    const field = error.errors?.[0]?.field
    if (field === 'username') return '账号格式不正确或已存在，请更换后重试。'
    if (field === 'displayName') return '显示名称长度必须为 1～64 个字符。'
    if (field === 'roleCodes') return '请选择至少一个有效角色，且不能重复。'
    if (field === 'temporaryPassword') return '临时密码需为 8～64 位，且至少包含字母和数字。'
    return '新增用户资料校验失败，请检查后重试。'
  }
  if (error.code === 'FORBIDDEN') return '当前账号无权创建用户。'
  return '用户创建失败，请稍后重试。'
}

async function submitCreate(): Promise<void> {
  if (creating.value) return
  const validationMessage = validateCreate()
  if (validationMessage) {
    createError.value = validationMessage
    return
  }
  creating.value = true
  createError.value = ''
  statusText.value = '正在创建用户……'
  try {
    await createManagedUser({
      username: createForm.username.trim(),
      displayName: createForm.displayName.trim(),
      roleCodes: [...createForm.roleCodes],
      temporaryPassword: createForm.temporaryPassword,
    })
    clearCreatePasswords()
    createDialogOpen.value = false
    Object.assign(filters, { keyword: '', roleCode: '', status: '' })
    page.value = 1
    statusText.value = '用户已新增；临时密码仅用于首次登录，新账号必须修改密码。'
    await loadUsers(true)
  } catch (error) {
    if (isSessionLost(error)) {
      userStore.clearSession()
      await router.replace(loginLocation('/admin/users'))
      return
    }
    createError.value = describeCreateError(error)
    statusText.value = '用户创建失败，未自动重试。'
  } finally {
    clearCreatePasswords()
    creating.value = false
  }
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

onMounted(() => {
  void loadRoles()
  void loadUsers()
})
</script>

<template>
  <main class="page-stack admin-users">
    <header class="page-heading">
      <div class="page-heading-copy">
        <span class="page-eyebrow">平台管理 / 用户管理</span>
        <h1>用户管理</h1>
        <p class="muted">管理账号资料、角色并集与启停状态；不提供删除入口。</p>
      </div>
      <div class="page-actions">
        <el-button :loading="loading" @click="loadUsers()">刷新</el-button>
        <el-button type="primary" :disabled="roles.length === 0 || rolesLoading" @click="openCreate">新增用户</el-button>
      </div>
    </header>

    <section class="surface-panel filter-panel" aria-labelledby="user-filter-title">
      <div class="panel-heading">
        <div>
          <h2 id="user-filter-title">用户筛选</h2>
          <p>按账号、显示名称、角色和状态定位需要管理的用户。</p>
        </div>
      </div>
      <el-form label-position="top" @submit.prevent="applyFilters">
        <div class="filter-grid">
          <el-form-item label="关键词">
            <el-input v-model="filters.keyword" placeholder="账号或显示名称" clearable maxlength="100" />
          </el-form-item>
          <el-form-item label="角色">
            <el-select v-model="filters.roleCode" placeholder="全部角色" clearable class="full-width">
              <el-option v-for="role in roles" :key="role.code" :label="role.name" :value="role.code" />
            </el-select>
          </el-form-item>
          <el-form-item label="账号状态">
            <el-select v-model="filters.status" placeholder="全部状态" clearable class="full-width">
              <el-option label="启用" value="ENABLED" />
              <el-option label="停用" value="DISABLED" />
            </el-select>
          </el-form-item>
        </div>
        <div class="filter-actions">
          <el-button type="primary" native-type="submit" :loading="loading">筛选</el-button>
          <el-button :disabled="loading" @click="resetFilters">重置</el-button>
        </div>
      </el-form>
    </section>

    <p class="page-status" role="status" aria-live="polite">{{ statusText }}</p>
    <el-alert v-if="errorMessage" type="error" :closable="false" show-icon title="用户列表加载失败" :description="errorMessage" />
    <el-alert v-if="rolesError" type="warning" :closable="false" show-icon title="角色加载失败" :description="rolesError" />
    <section v-if="loading && !users" class="surface-panel state-panel" aria-label="正在加载用户列表">
      <el-skeleton :rows="7" animated />
    </section>
    <div v-else-if="!loading && users && users.items.length === 0" class="page-empty">
      <strong>暂无符合条件的用户</strong>
      <p>可以调整关键词、角色或账号状态后重新筛选。</p>
    </div>
    <section v-else-if="users" class="table-panel users-table-panel" aria-labelledby="users-table-title">
      <div class="table-toolbar">
        <div class="panel-heading table-heading">
          <div>
            <h2 id="users-table-title">用户列表</h2>
            <p>共 {{ users.total }} 个用户；角色按权限并集展示。</p>
          </div>
        </div>
      </div>
      <div class="table-scroll">
        <el-table :data="users.items" stripe v-loading="loading" aria-label="用户列表">
          <el-table-column prop="username" label="账号" min-width="150" />
          <el-table-column prop="displayName" label="显示名称" min-width="140" />
          <el-table-column label="角色" min-width="190">
            <template #default="{ row }">
              <div class="role-tags">
                <el-tag v-for="role in row.roles" :key="role.code" type="info" size="small" class="role-tag">{{ role.name }}</el-tag>
              </div>
            </template>
          </el-table-column>
          <el-table-column label="状态" width="100">
            <template #default="{ row }">
              <el-tag :type="row.status === 'ENABLED' ? 'success' : 'danger'" size="small">
                {{ statusLabels[row.status] }}
              </el-tag>
            </template>
          </el-table-column>
          <el-table-column label="必须改密" width="110">
            <template #default="{ row }">
              <el-tag :type="row.mustChangePassword ? 'warning' : 'info'" size="small">
                {{ row.mustChangePassword ? '是' : '否' }}
              </el-tag>
            </template>
          </el-table-column>
          <el-table-column label="最近登录" min-width="170">
            <template #default="{ row }">{{ formatTime(row.lastLoginAt) }}</template>
          </el-table-column>
          <el-table-column prop="version" label="版本" width="80" />
          <el-table-column label="操作" width="110" fixed="right">
            <template #default="{ row }">
              <el-button link type="primary" @click="selectedUserId = row.id">查看详情</el-button>
            </template>
          </el-table-column>
        </el-table>
      </div>

      <div v-if="users && users.total > 0" class="table-footer table-pagination">
        <el-pagination
          :current-page="page"
          :page-size="pageSize"
          :total="users.total"
          :page-sizes="[20, 50, 100]"
          layout="total, sizes, prev, pager, next"
          @current-change="changePage"
          @size-change="changePageSize"
        />
      </div>
    </section>

    <UserDetailDrawer
      v-if="selectedUserId"
      :model-value="true"
      :user-id="selectedUserId"
      :roles="roles"
      @update:model-value="selectedUserId = ''"
      @changed="loadUsers(true)"
    />

    <el-dialog
      v-model="createDialogOpen"
      title="新增用户"
      width="min(560px, calc(100vw - 32px))"
      :close-on-click-modal="false"
      :close-on-press-escape="false"
      :show-close="!creating"
      @closed="clearCreatePasswords"
    >
      <el-form class="create-form" label-position="top" @submit.prevent="submitCreate">
        <el-form-item label="账号">
          <el-input v-model="createForm.username" autocomplete="off" minlength="3" maxlength="50" show-word-limit />
        </el-form-item>
        <el-form-item label="显示名称">
          <el-input v-model="createForm.displayName" autocomplete="off" maxlength="64" show-word-limit />
        </el-form-item>
        <el-form-item label="角色（可多选）">
          <el-checkbox-group v-model="createForm.roleCodes">
            <el-checkbox v-for="role in roles" :key="role.code" :value="role.code">{{ role.name }}</el-checkbox>
          </el-checkbox-group>
        </el-form-item>
        <el-form-item label="临时密码">
          <el-input
            v-model="createForm.temporaryPassword"
            type="password"
            autocomplete="new-password"
            minlength="8"
            maxlength="64"
          />
        </el-form-item>
        <el-form-item label="确认临时密码">
          <el-input
            v-model="createForm.confirmPassword"
            type="password"
            autocomplete="new-password"
            minlength="8"
            maxlength="64"
          />
        </el-form-item>
        <p class="muted">密码仅通过本次请求提交，不写入日志或回显；新用户首次登录必须改密。</p>
        <p v-if="createError" class="error" role="alert">{{ createError }}</p>
      </el-form>
      <template #footer>
        <el-button :disabled="creating" @click="closeCreate">取消</el-button>
        <el-button type="primary" :loading="creating" @click="submitCreate">创建用户</el-button>
      </template>
    </el-dialog>
  </main>
</template>

<style scoped>
.admin-users {
  min-width: 0;
}

.page-eyebrow {
  display: block;
  margin-bottom: 7px;
  color: var(--elp-primary);
  font-size: 12px;
  font-weight: 700;
  letter-spacing: 2px;
}

.page-status {
  min-height: 20px;
  margin: 0;
  color: var(--elp-muted);
  font-size: 13px;
}

.filter-panel,
.state-panel {
  padding: 20px;
}

.filter-grid {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: 0 16px;
  min-width: 0;
}

.filter-grid :deep(.el-form-item) {
  min-width: 0;
}

.filter-actions {
  display: flex;
  flex-wrap: wrap;
  justify-content: flex-end;
  gap: 10px;
}

.full-width {
  width: 100%;
}

.table-heading {
  margin-bottom: 0;
}

.table-scroll {
  width: 100%;
  min-width: 0;
  overflow-x: auto;
}

.table-pagination :deep(.el-pagination) {
  flex-wrap: wrap;
  justify-content: flex-end;
  gap: 8px 4px;
}

.role-tags {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
}

.role-tag {
  margin: 0;
}

.create-form {
  min-width: 0;
}

.error {
  margin: 0;
  color: var(--elp-danger);
}

@media (max-width: 1000px) {
  .filter-grid {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }
}

@media (max-width: 760px) {
  .page-heading {
    flex-direction: column;
    align-items: flex-start;
  }

  .page-actions {
    width: 100%;
  }
}

@media (max-width: 680px) {
  .filter-panel,
  .state-panel {
    padding: 16px;
  }

  .filter-grid {
    grid-template-columns: 1fr;
  }

  .filter-actions {
    justify-content: flex-start;
  }
}
</style>
