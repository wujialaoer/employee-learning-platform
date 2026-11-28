<script setup lang="ts">
import { onMounted, reactive, ref } from 'vue'
import { useRouter } from 'vue-router'

import { createCategory, getAdminCategories, updateCategory } from '@/api/admin/categories'
import { ApiError } from '@/api/client'
import { loginLocation } from '@/api/auth/redirect'
import { isSessionLost } from '@/api/auth/auth'
import type { CategoryData } from '@/api/management/types'
import { useUserStore } from '@/stores/user'

const router = useRouter()
const userStore = useUserStore()
const categories = ref<CategoryData[]>([])
const loading = ref(false)
const submitting = ref(false)
const errorMessage = ref('')
const statusText = ref('正在加载分类……')
const dialogOpen = ref(false)
const editing = ref<CategoryData | null>(null)
const disableConfirmed = ref(false)
const formError = ref('')
const form = reactive({ name: '', sortOrder: 0, enabled: true })

async function loadCategories(preserveFeedback = false): Promise<void> {
  if (loading.value) return
  loading.value = true
  if (!preserveFeedback) {
    errorMessage.value = ''
    statusText.value = '正在加载分类……'
  }
  try {
    categories.value = await getAdminCategories()
    if (!preserveFeedback) statusText.value = `共 ${categories.value.length} 个分类。`
  } catch (error) {
    if (isSessionLost(error)) {
      userStore.clearSession()
      await router.replace(loginLocation('/admin/categories'))
      return
    }
    errorMessage.value = error instanceof Error ? error.message : '分类加载失败'
    statusText.value = '分类加载失败，请重试。'
  } finally {
    loading.value = false
  }
}

function openCreate(): void {
  editing.value = null
  Object.assign(form, { name: '', sortOrder: 0, enabled: true })
  disableConfirmed.value = false
  formError.value = ''
  dialogOpen.value = true
}

function openEdit(category: CategoryData): void {
  editing.value = category
  Object.assign(form, { name: category.name, sortOrder: category.sortOrder, enabled: category.enabled })
  disableConfirmed.value = false
  formError.value = ''
  dialogOpen.value = true
}

async function submitForm(): Promise<void> {
  if (submitting.value) return
  const name = form.name.trim()
  if (!name || name.length > 50) {
    formError.value = '分类名称长度必须为 1～50 个字符。'
    return
  }
  if (!Number.isInteger(form.sortOrder) || form.sortOrder < 0) {
    formError.value = '排序必须是非负整数。'
    return
  }
  if (editing.value?.enabled && !form.enabled && !disableConfirmed.value) {
    formError.value = '停用分类会影响新的课程选择，请确认。'
    return
  }
  submitting.value = true
  formError.value = ''
  try {
    if (editing.value) {
      await updateCategory(editing.value.id, { ...form, name, version: editing.value.version })
    } else {
      await createCategory({ ...form, name })
    }
    dialogOpen.value = false
    statusText.value = editing.value ? '分类已更新。' : '分类已新增。'
    editing.value = null
    await loadCategories(true)
  } catch (error) {
    if (isSessionLost(error)) {
      userStore.clearSession()
      await router.replace(loginLocation('/admin/categories'))
      return
    }
    if (error instanceof ApiError && error.code === 'VERSION_CONFLICT') {
      dialogOpen.value = false
      statusText.value = '分类版本已变化，已刷新列表，请重新编辑。'
    } else {
      formError.value = error instanceof Error ? error.message : '分类保存失败'
      return
    }
    await loadCategories(true)
  } finally {
    submitting.value = false
  }
}

function formatTime(value: string): string {
  const date = new Date(value)
  if (Number.isNaN(date.getTime())) return value
  return new Intl.DateTimeFormat('zh-CN', {
    timeZone: 'Asia/Shanghai', year: 'numeric', month: '2-digit', day: '2-digit', hour: '2-digit', minute: '2-digit', hour12: false,
  }).format(date)
}

onMounted(() => {
  void loadCategories()
})
</script>

<template>
  <main class="page-stack">
    <div class="page-heading">
      <div>
        <h1>分类管理</h1>
        <p class="muted">分类只可启停，不提供删除；已有课程保留历史关联。</p>
      </div>
      <nav class="nav-links" aria-label="管理入口">
        <el-button @click="router.push('/admin/courses')">全部课程</el-button>
        <el-button @click="router.push('/admin/reviews')">评价管理</el-button>
        <el-button type="primary" @click="openCreate">新增分类</el-button>
      </nav>
    </div>

    <p class="status" role="status" aria-live="polite">{{ statusText }}</p>
    <el-alert v-if="errorMessage" type="error" :closable="false" show-icon title="分类加载失败" :description="errorMessage" />
    <div v-if="loading" class="state">正在加载分类……</div>
    <el-empty v-else-if="categories.length === 0" description="暂无分类" />
    <el-table v-else :data="categories" stripe>
      <el-table-column prop="name" label="名称" min-width="180" />
      <el-table-column prop="sortOrder" label="排序" width="100" />
      <el-table-column label="状态" width="100">
        <template #default="{ row }"><el-tag :type="row.enabled ? 'success' : 'info'" size="small">{{ row.enabled ? '启用' : '停用' }}</el-tag></template>
      </el-table-column>
      <el-table-column prop="courseCount" label="关联课程" width="110" />
      <el-table-column prop="version" label="版本" width="90" />
      <el-table-column label="创建时间" min-width="170"><template #default="{ row }">{{ formatTime(row.createdAt) }}</template></el-table-column>
      <el-table-column label="操作" width="100" fixed="right">
        <template #default="{ row }"><el-button link type="primary" @click="openEdit(row)">编辑</el-button></template>
      </el-table-column>
    </el-table>

    <el-dialog v-model="dialogOpen" :title="editing ? '编辑分类' : '新增分类'" width="520" :close-on-click-modal="false">
      <el-form label-position="top">
        <el-form-item label="分类名称">
          <el-input v-model="form.name" maxlength="50" show-word-limit />
        </el-form-item>
        <el-form-item label="排序">
          <el-input-number v-model="form.sortOrder" :min="0" :step="1" />
        </el-form-item>
        <el-form-item label="状态">
          <el-switch v-model="form.enabled" active-text="启用" inactive-text="停用" />
        </el-form-item>
        <el-checkbox v-if="editing?.enabled && !form.enabled" v-model="disableConfirmed">
          我确认停用该分类；已有课程保留关联，但不可再选择该分类。
        </el-checkbox>
      </el-form>
      <p v-if="formError" class="error" role="alert">{{ formError }}</p>
      <template #footer>
        <el-button :disabled="submitting" @click="dialogOpen = false">取消</el-button>
        <el-button type="primary" :loading="submitting" @click="submitForm">保存</el-button>
      </template>
    </el-dialog>
  </main>
</template>

<style scoped>
.page-stack { display: grid; gap: 18px; max-width: 1200px; margin: 0 auto; padding: 24px 18px; }
.page-heading, .nav-links { display: flex; flex-wrap: wrap; align-items: center; gap: 12px; }
.page-heading { justify-content: space-between; }
.page-heading h1 { margin: 0; }
.muted, .status { margin: 0; color: #6b7280; font-size: 13px; }
.state { padding: 28px; border: 1px dashed #d1d5db; border-radius: 8px; text-align: center; }
.error { color: #b91c1c; }
</style>
