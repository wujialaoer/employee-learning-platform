<script setup lang="ts">
import { onMounted, reactive, ref, watch } from 'vue'

import { getLearnerStatistics } from '@/api/statistics/admin'
import type { LearnerDetailData } from '@/api/statistics/admin'

const props = withDefaults(defineProps<{
  modelValue: boolean
  userId: string
  learnerName: string
  courseOptions?: Array<{ id: string; title: string }>
  categoryOptions?: Array<{ id: string; name: string }>
}>(), {
  courseOptions: () => [],
  categoryOptions: () => [],
})
const emit = defineEmits<{ 'update:modelValue': [value: boolean] }>()
const detail = ref<LearnerDetailData | null>(null)
const loading = ref(false)
const errorMessage = ref('')
const filters = reactive({
  dateFrom: '',
  dateTo: '',
  courseId: '',
  categoryId: '',
  status: '' as '' | 'NOT_STARTED' | 'IN_PROGRESS' | 'COMPLETED',
})
const page = ref(1)
const pageSize = ref(20)
const statusLabels = { NOT_STARTED: '未开始', IN_PROGRESS: '学习中', COMPLETED: '已完成' } as const
let loadToken = 0

async function load(): Promise<void> {
  if (!props.modelValue || !props.userId) return
  const token = ++loadToken
  loading.value = true
  errorMessage.value = ''
  try {
    const next = await getLearnerStatistics(props.userId, {
      dateFrom: filters.dateFrom || undefined,
      dateTo: filters.dateTo || undefined,
      courseId: filters.courseId || undefined,
      categoryId: filters.categoryId || undefined,
      status: filters.status || undefined,
      page: page.value,
      pageSize: pageSize.value,
    })
    // 抽屉快速切换学员时迟到响应不得覆盖当前学员的数据（D-045 M16）。
    if (token !== loadToken) return
    detail.value = next
  } catch (error) {
    if (token !== loadToken) return
    errorMessage.value = error instanceof Error && error.message !== 'Network Error'
      ? error.message
      : '学员跨课程明细加载失败，请检查网络后重试。'
  } finally {
    if (token === loadToken) loading.value = false
  }
}

function applyFilters(): void {
  if (filters.dateFrom && filters.dateTo && filters.dateFrom > filters.dateTo) {
    errorMessage.value = '开始日期不得晚于结束日期。'
    return
  }
  page.value = 1
  void load()
}

function formatTime(value: string | null): string {
  if (!value) return '—'
  const date = new Date(value)
  if (Number.isNaN(date.getTime())) return value
  return new Intl.DateTimeFormat('zh-CN', {
    timeZone: 'Asia/Shanghai', year: 'numeric', month: '2-digit', day: '2-digit',
    hour: '2-digit', minute: '2-digit', hour12: false,
  }).format(date)
}

watch(() => props.modelValue, (open) => {
  if (open) {
    page.value = 1
    void load()
  }
})
onMounted(() => {
  if (props.modelValue) void load()
})
</script>

<template>
  <el-drawer
    :model-value="modelValue"
    title="学员跨课程明细"
    :size="'min(980px, 94vw)'"
    modal-class="elp-transparent-modal"
    :close-on-click-modal="true"
    @update:model-value="emit('update:modelValue', $event)"
  >
    <p class="learner-title">{{ learnerName }} 的学习记录</p>
    <div class="filters">
      <el-select v-if="courseOptions.length > 0" v-model="filters.courseId" placeholder="全部可见课程" clearable class="full-width">
        <el-option v-for="course in courseOptions" :key="course.id" :label="course.title" :value="course.id" />
      </el-select>
      <el-input v-else v-model="filters.courseId" placeholder="课程 ID（可选）" clearable />
      <el-select v-model="filters.categoryId" placeholder="全部分类" clearable class="full-width">
        <el-option v-for="category in categoryOptions" :key="category.id" :label="category.name" :value="category.id" />
      </el-select>
      <el-select v-model="filters.status" placeholder="全部状态" clearable class="full-width">
        <el-option label="未开始" value="NOT_STARTED" />
        <el-option label="学习中" value="IN_PROGRESS" />
        <el-option label="已完成" value="COMPLETED" />
      </el-select>
      <el-input v-model="filters.dateFrom" type="date" aria-label="开始日期" />
      <el-input v-model="filters.dateTo" type="date" aria-label="结束日期" />
      <el-button type="primary" :loading="loading" @click="applyFilters">筛选</el-button>
    </div>
    <p v-if="errorMessage" class="error" role="alert">{{ errorMessage }}</p>
    <p v-if="loading" role="status" aria-live="polite">正在加载学员跨课程明细……</p>
    <el-empty v-else-if="detail && detail.items.length === 0" description="暂无可见课程学习记录" />
    <el-table v-else-if="detail" :data="detail.items" stripe>
      <el-table-column prop="courseTitle" label="课程" min-width="170" />
      <el-table-column prop="lecturer.displayName" label="讲师" min-width="120" />
      <el-table-column label="状态" width="100">
        <template #default="{ row }">{{ statusLabels[row.status] }}</template>
      </el-table-column>
      <el-table-column label="完成 / 有效视频" min-width="140">
        <template #default="{ row }">{{ row.completedVideoCount }} / {{ row.totalVideoCount }}</template>
      </el-table-column>
      <el-table-column label="最近学习" min-width="170"><template #default="{ row }">{{ formatTime(row.lastLearnedAt) }}</template></el-table-column>
      <el-table-column label="开始时间" min-width="170"><template #default="{ row }">{{ formatTime(row.startedAt) }}</template></el-table-column>
      <el-table-column label="完成时间" min-width="170"><template #default="{ row }">{{ formatTime(row.completedAt) }}</template></el-table-column>
    </el-table>
    <el-pagination
      v-if="detail && detail.total > 0"
      :current-page="page" :page-size="pageSize" :total="detail.total"
      layout="prev, pager, next, total" @current-change="page = $event; load()"
    />
  </el-drawer>
</template>

<style scoped>
.learner-title {
  margin: 0 0 16px;
  color: var(--elp-navy, #101d3f);
  font-size: 16px;
  font-weight: 650;
}

.filters {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: 10px;
  align-items: end;
  margin-bottom: 18px;
  padding: 14px;
  border: 1px solid var(--elp-border, #e5eaf2);
  border-radius: 12px;
  background: var(--elp-surface-soft, #f8fafc);
}

.full-width {
  width: 100%;
}

.error {
  margin: 0 0 12px;
  padding: 9px 11px;
  border: 1px solid #fecaca;
  border-radius: 9px;
  background: #fef2f2;
  color: #b91c1c;
  font-size: 12px;
}

:deep(.el-table) {
  overflow: hidden;
  border: 1px solid var(--elp-border, #e5eaf2);
  border-radius: 11px;
}

:deep(.el-pagination) {
  justify-content: flex-end;
  flex-wrap: wrap;
  gap: 6px;
  margin-top: 16px;
}

@media (max-width: 900px) {
  .filters {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }
}

@media (max-width: 600px) {
  .filters {
    grid-template-columns: 1fr;
  }
}
</style>
