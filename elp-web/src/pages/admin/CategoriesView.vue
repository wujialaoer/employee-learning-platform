<script setup lang="ts">
import { computed, onMounted, reactive, ref, watch } from 'vue'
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
const categoryKeyword = ref('')
const categoryStatus = ref<'' | 'ENABLED' | 'DISABLED'>('')
const page = ref(1)
const pageSize = ref(20)

const filteredCategories = computed(() => {
  const keyword = categoryKeyword.value.trim().toLocaleLowerCase('zh-CN')
  return categories.value.filter((category) => {
    const matchesKeyword = !keyword || category.name.toLocaleLowerCase('zh-CN').includes(keyword)
    const matchesStatus = !categoryStatus.value
      || (categoryStatus.value === 'ENABLED' ? category.enabled : !category.enabled)
    return matchesKeyword && matchesStatus
  })
})

const pagedCategories = computed(() => filteredCategories.value.slice(
  (page.value - 1) * pageSize.value,
  page.value * pageSize.value,
))

watch(filteredCategories, (items) => {
  const totalPages = Math.max(1, Math.ceil(items.length / pageSize.value))
  if (page.value > totalPages) page.value = totalPages
})

watch([categoryKeyword, categoryStatus], () => {
  page.value = 1
})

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

function resetFilters(): void {
  categoryKeyword.value = ''
  categoryStatus.value = ''
  page.value = 1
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
  <main class="page-stack categories-page">
    <header class="page-heading">
      <div class="page-heading-copy">
        <h1>分类管理</h1>
        <p class="muted">分类只可启停，不提供删除；已有课程保留历史关联。</p>
      </div>
      <div class="page-actions">
        <el-button type="primary" @click="openCreate">新增分类</el-button>
      </div>
    </header>

    <p class="page-status" role="status" aria-live="polite">{{ statusText }}</p>
    <el-alert
      v-if="errorMessage"
      type="error"
      :closable="false"
      show-icon
      title="分类加载失败"
      :description="errorMessage"
    >
      <el-button type="primary" plain :loading="loading" @click="loadCategories()">重新加载</el-button>
    </el-alert>

    <section v-if="loading || categories.length || !errorMessage" class="table-panel" aria-label="分类列表">
      <el-form class="table-toolbar category-toolbar" label-position="left" @submit.prevent>
        <div class="category-filter-fields">
          <el-form-item label="分类名称">
            <el-input v-model="categoryKeyword" name="categoryKeyword" placeholder="搜索分类名称" clearable />
          </el-form-item>
          <el-form-item label="状态">
            <el-select v-model="categoryStatus" name="categoryStatus" class="full-width" clearable placeholder="全部状态">
              <el-option label="启用" value="ENABLED" />
              <el-option label="停用" value="DISABLED" />
            </el-select>
          </el-form-item>
        </div>
        <div class="filter-actions">
          <el-button :disabled="!categoryKeyword && !categoryStatus" @click="resetFilters">重置筛选</el-button>
        </div>
      </el-form>

      <el-skeleton v-if="loading && categories.length === 0" class="table-skeleton" :rows="6" animated />
      <template v-else>
        <div v-if="filteredCategories.length === 0" class="page-empty table-empty">
          <strong>{{ categories.length === 0 ? '暂无分类' : '暂无符合条件的分类' }}</strong>
          <p>{{ categories.length === 0 ? '点击“新增分类”创建第一个分类。' : '请调整名称或状态筛选条件。' }}</p>
        </div>
        <div v-else class="table-scroll">
          <el-table :data="pagedCategories" v-loading="loading" stripe>
          <el-table-column prop="name" label="名称" min-width="180" />
          <el-table-column prop="sortOrder" label="排序" width="100" />
          <el-table-column label="状态" width="100">
            <template #default="{ row }">
              <el-tag :type="row.enabled ? 'success' : 'info'" size="small">{{ row.enabled ? '启用' : '停用' }}</el-tag>
            </template>
          </el-table-column>
          <el-table-column prop="courseCount" label="关联课程" width="110" />
          <el-table-column prop="version" label="版本" width="90" />
          <el-table-column label="创建时间" min-width="170">
            <template #default="{ row }">{{ formatTime(row.createdAt) }}</template>
          </el-table-column>
          <el-table-column label="操作" width="100" fixed="right">
            <template #default="{ row }"><el-button link type="primary" @click="openEdit(row)">编辑</el-button></template>
          </el-table-column>
          </el-table>
        </div>
      </template>

      <div v-if="filteredCategories.length > 0" class="table-footer table-pagination">
        <el-pagination
          :current-page="page"
          :page-size="pageSize"
          :total="filteredCategories.length"
          layout="prev, pager, next, total"
          @current-change="page = $event"
        />
      </div>
    </section>

    <el-dialog
      v-model="dialogOpen"
      :title="editing ? '编辑分类' : '新增分类'"
      width="min(520px, calc(100vw - 32px))"
      :close-on-click-modal="false"
      :close-on-press-escape="!submitting"
      :show-close="!submitting"
    >
      <el-form label-position="top" @submit.prevent="submitForm">
        <el-form-item label="分类名称">
          <el-input v-model="form.name" maxlength="50" show-word-limit :disabled="submitting" />
        </el-form-item>
        <el-form-item label="排序">
          <el-input-number v-model="form.sortOrder" :min="0" :step="1" :disabled="submitting" />
        </el-form-item>
        <el-form-item label="状态">
          <el-switch v-model="form.enabled" active-text="启用" inactive-text="停用" :disabled="submitting" />
        </el-form-item>
        <el-checkbox
          v-if="editing?.enabled && !form.enabled"
          v-model="disableConfirmed"
          :disabled="submitting"
        >
          我确认停用该分类；已有课程保留关联，但不可再选择该分类。
        </el-checkbox>
      </el-form>
      <p v-if="formError" class="error" role="alert">{{ formError }}</p>
      <template #footer>
        <el-button :disabled="submitting" @click="dialogOpen = false">取消</el-button>
        <el-button type="primary" :loading="submitting" :disabled="submitting" @click="submitForm">保存</el-button>
      </template>
    </el-dialog>
  </main>
</template>

<style scoped>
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

.category-toolbar {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 10px;
}

.category-filter-fields {
  display: flex;
  flex: 1 1 auto;
  flex-wrap: wrap;
  gap: 10px;
  min-width: 0;
}

.category-filter-fields :deep(.el-form-item) {
  min-width: 0;
  margin: 0;
}

.category-filter-fields :deep(.el-input),
.category-filter-fields :deep(.el-select) {
  width: 160px;
}

.category-filter-fields :deep(.el-input__wrapper),
.category-filter-fields :deep(.el-select__wrapper) {
  min-height: 32px;
}

.filter-actions {
  display: flex;
  flex: 0 0 auto;
  flex-wrap: wrap;
  gap: 10px;
  margin-left: auto;
}

.full-width {
  width: 160px;
}

.table-skeleton {
  padding: 24px;
}

.table-empty {
  border: 0;
  border-radius: 0;
  box-shadow: none;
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

.error {
  margin: 14px 0 0;
  color: var(--elp-danger);
  font-size: 13px;
}

@media (max-width: 760px) {
  .page-heading {
    align-items: flex-start;
    flex-direction: column;
  }

  .page-actions {
    width: 100%;
  }

  .table-pagination {
    justify-content: flex-start;
  }
}
</style>
