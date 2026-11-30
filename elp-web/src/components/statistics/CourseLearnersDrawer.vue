<script setup lang="ts">
import { onMounted, reactive, ref, watch } from 'vue'

import { getCourseLearners } from '@/api/statistics/admin'
import type { LearnerStatisticsListData } from '@/api/statistics/admin'

const props = defineProps<{
  modelValue: boolean
  courseId: string
  courseTitle: string
}>()
const emit = defineEmits<{
  'update:modelValue': [value: boolean]
  'view-learner': [learnerId: string, learnerName: string]
}>()
const learners = ref<LearnerStatisticsListData | null>(null)
const loading = ref(false)
const errorMessage = ref('')
const filters = reactive({ keyword: '', status: '' as '' | 'NOT_STARTED' | 'IN_PROGRESS' | 'COMPLETED' })
const page = ref(1)
const pageSize = ref(20)
const statusLabels = { NOT_STARTED: '未开始', IN_PROGRESS: '学习中', COMPLETED: '已完成' } as const
let loadToken = 0

async function load(): Promise<void> {
  if (!props.modelValue || !props.courseId) return
  const token = ++loadToken
  loading.value = true
  errorMessage.value = ''
  try {
    const next = await getCourseLearners(props.courseId, {
      keyword: filters.keyword || undefined,
      status: filters.status || undefined,
      page: page.value,
      pageSize: pageSize.value,
    })
    // 抽屉快速切换时迟到响应不得覆盖当前课程的数据（D-045 M16）。
    if (token !== loadToken) return
    learners.value = next
  } catch (error) {
    if (token !== loadToken) return
    errorMessage.value = error instanceof Error ? error.message : '学员明细加载失败'
  } finally {
    if (token === loadToken) loading.value = false
  }
}

function applyFilters(): void {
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
    title="课程学员明细"
    :size="'min(860px, 94vw)'"
    modal-class="elp-transparent-modal"
    :close-on-click-modal="true"
    @update:model-value="emit('update:modelValue', $event)"
  >
    <p class="course-title">{{ courseTitle }}</p>
    <div class="filters">
      <el-input v-model="filters.keyword" placeholder="学员姓名或账号" clearable @keyup.enter="applyFilters" />
      <el-select v-model="filters.status" placeholder="全部状态" clearable>
        <el-option label="未开始" value="NOT_STARTED" />
        <el-option label="学习中" value="IN_PROGRESS" />
        <el-option label="已完成" value="COMPLETED" />
      </el-select>
      <el-button type="primary" :loading="loading" @click="applyFilters">筛选</el-button>
    </div>
    <p v-if="errorMessage" class="error" role="alert">{{ errorMessage }}</p>
    <p v-if="loading" role="status" aria-live="polite">正在加载学员明细……</p>
    <el-empty v-else-if="learners && learners.items.length === 0" description="暂无符合条件的学员" />
    <el-table v-else-if="learners" :data="learners.items" stripe>
      <el-table-column prop="learner.displayName" label="学员" min-width="130" />
      <el-table-column label="状态" width="100">
        <template #default="{ row }">{{ statusLabels[row.status] }}</template>
      </el-table-column>
      <el-table-column label="完成 / 有效视频" min-width="140">
        <template #default="{ row }">{{ row.completedVideoCount }} / {{ row.totalVideoCount }}</template>
      </el-table-column>
      <el-table-column label="最近学习" min-width="170"><template #default="{ row }">{{ formatTime(row.lastLearnedAt) }}</template></el-table-column>
      <el-table-column label="开始时间" min-width="170"><template #default="{ row }">{{ formatTime(row.startedAt) }}</template></el-table-column>
      <el-table-column label="完成时间" min-width="170"><template #default="{ row }">{{ formatTime(row.completedAt) }}</template></el-table-column>
      <el-table-column label="操作" width="120" fixed="right">
        <template #default="{ row }">
          <el-button link type="primary" @click="emit('view-learner', row.learner.id, row.learner.displayName)">跨课程明细</el-button>
        </template>
      </el-table-column>
    </el-table>
    <el-pagination
      v-if="learners && learners.total > 0"
      :current-page="page" :page-size="pageSize" :total="learners.total"
      layout="prev, pager, next, total" @current-change="page = $event; load()"
    />
  </el-drawer>
</template>

<style scoped>
.course-title {
  margin: 0 0 16px;
  color: var(--elp-navy, #101d3f);
  font-size: 16px;
  font-weight: 650;
}

.filters {
  display: grid;
  grid-template-columns: minmax(0, 1fr) 150px auto;
  gap: 10px;
  margin-bottom: 18px;
  padding: 14px;
  border: 1px solid var(--elp-border, #e5eaf2);
  border-radius: 12px;
  background: var(--elp-surface-soft, #f8fafc);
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

.filters + p[role='status'] {
  color: var(--elp-muted, #64748b);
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

@media (max-width: 700px) {
  .filters {
    grid-template-columns: 1fr;
  }
}
</style>
