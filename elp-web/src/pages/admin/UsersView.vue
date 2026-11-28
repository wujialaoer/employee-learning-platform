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
    <div class="page-heading">
      <div>
        <h1>用户管理</h1>
        <p class="muted">管理账号资料、角色并集与启停状态；不提供删除入口。</p>
      </div>
      <nav class="nav-links" aria-label="用户管理操作">
        <el-button @click="router.push('/admin/dashboard')">返回工作台</el-button>
        <el-button :loading="loading" @click="loadUsers()">刷新</el-button>
        <el-button type="primary" :disabled="roles.length === 0 || rolesLoading" @click="openCreate">新增用户</el-button>
      </nav>
    </div>

    <el-card class="filter-card">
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
    </el-card>

    <p class="status" role="status" aria-live="polite">{{ statusText }}</p>
    <el-alert v-if="errorMessage" type="error" :closable="false" show-icon title="用户列表加载失败" :description="errorMessage" />
    <el-alert v-if="rolesError" type="warning" :closable="false" show-icon title="角色加载失败" :description="rolesError" />
    <el-empty v-if="!loading && users && users.items.length === 0" description="暂无符合条件的用户" />
    <el-table v-else-if="users" :data="users.items" stripe v-loading="loading">
      <el-table-column prop="username" label="账号" min-width="150" />
      <el-table-column prop="displayName" label="显示名称" min-width="140" />
      <el-table-column label="角色" min-width="190">
        <template #default="{ row }">
          <el-tag v-for="role in row.roles" :key="role.code" size="small" class="role-tag">{{ role.name }}</el-tag>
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

    <div v-if="users && users.total > 0" class="table-footer">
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
      width="560"
      :close-on-click-modal="false"
      :close-on-press-escape="false"
      :show-close="!creating"
      @closed="clearCreatePasswords"
    >
      <el-form label-position="top" @submit.prevent="submitCreate">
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
.page-stack {
  display: grid;
  gap: 18px;
  max-width: 1440px;
  margin: 0 auto;
  padding: 24px 18px;
}
.page-heading,
.nav-links,
.filter-actions,
.table-footer {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 12px;
}
.page-heading {
  justify-content: space-between;
}
.page-heading h1 {
  margin: 0;
}
.muted,
.status {
  margin: 0;
  color: #6b7280;
  font-size: 13px;
}
.error {
  margin: 0;
  color: #b91c1c;
}
.filter-grid {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: 0 16px;
}
.full-width {
  width: 100%;
}
.role-tag {
  margin-right: 6px;
}
.table-footer {
  justify-content: flex-end;
}
@media (max-width: 900px) {
  .filter-grid {
    grid-template-columns: 1fr;
  }
}
</style>
