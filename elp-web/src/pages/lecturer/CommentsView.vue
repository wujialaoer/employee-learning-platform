<script setup lang="ts">
import { onBeforeUnmount, onMounted, reactive, ref } from 'vue'
import { useRouter } from 'vue-router'

import type { CommentReply } from '@/api/comment-types'
import { createCommentReply, getManagementComments } from '@/api/management/comments'
import type { ManagementCommentItem, ManagementCommentListData } from '@/api/management/comment-types'
import { describeManagementError, listCourses } from '@/api/management/courses'
import CommentReplyForm from '@/components/comment/CommentReplyForm.vue'
import CommentReplyTree from '@/components/comment/CommentReplyTree.vue'
import { useSessionGuard } from '@/composables/useSessionGuard'
import { formatDateTime } from '@/utils/format'

const router = useRouter()
const { userStore, handleSessionLost } = useSessionGuard()
const data = ref<ManagementCommentListData | null>(null)
const courseOptions = ref<Array<{ id: string; title: string }>>([])
const loading = ref(false)
const errorMessage = ref('')
const statusText = ref('正在加载课程评价……')
const replyingId = ref('')
const replySubmitting = ref(false)
const filters = reactive({
  courseId: '',
  replied: 'all' as 'all' | 'true' | 'false',
})
const page = ref(1)
const pageSize = ref(20)
let generation = 0

const formatTime = formatDateTime

function countReplies(replies: CommentReply[] | undefined): number {
  if (!replies || replies.length === 0) return 0
  return replies.reduce((sum, item) => sum + 1 + countReplies(item.replies), 0)
}

async function loadCourseOptions(): Promise<void> {
  try {
    const courses = await listCourses({ page: 1, pageSize: 100 })
    courseOptions.value = courses.items.map((item) => ({
      id: item.courseId,
      title: item.courseTitle,
    }))
  } catch {
    // 课程筛选选项失败不阻断评论列表加载
  }
}

async function loadComments(): Promise<void> {
  const currentGen = ++generation
  loading.value = true
  errorMessage.value = ''
  statusText.value = '正在加载课程评价……'
  try {
    const result = await getManagementComments({
      courseId: filters.courseId || undefined,
      replied: filters.replied === 'all' ? undefined : filters.replied === 'true',
      page: page.value,
      pageSize: pageSize.value,
    })
    if (currentGen !== generation) return
    data.value = result
    statusText.value = `共 ${result.total} 条本人课程评价。`
  } catch (error) {
    if (currentGen !== generation) return
    if (await handleSessionLost(error, '/lecturer/comments')) return
    const display = describeManagementError(error)
    if (display.code === 'FORBIDDEN') {
      await router.replace('/403')
      return
    }
    errorMessage.value = display.message
    statusText.value = '课程评价加载失败，请重试。'
  } finally {
    if (currentGen === generation) loading.value = false
  }
}

function applyFilters(): void {
  page.value = 1
  void loadComments()
}

function resetFilters(): void {
  filters.courseId = ''
  filters.replied = 'all'
  applyFilters()
}

function changePage(next: number): void {
  page.value = next
  void loadComments()
}

function startReply(commentId: string): void {
  replyingId.value = commentId
  errorMessage.value = ''
}

function cancelReply(): void {
  replyingId.value = ''
}

async function submitReply(commentId: string, content: string): Promise<void> {
  if (replySubmitting.value) return
  replySubmitting.value = true
  errorMessage.value = ''
  statusText.value = '正在发布回复……'
  try {
    await createCommentReply(commentId, content)
    replyingId.value = ''
    statusText.value = '回复发布成功。'
    await loadComments()
  } catch (error) {
    errorMessage.value = describeManagementError(error).message
    statusText.value = '回复发布失败，请重试。'
  } finally {
    replySubmitting.value = false
  }
}

function canReplyItem(item: ManagementCommentItem): boolean {
  return item.moderationStatus === 'VISIBLE'
}

onBeforeUnmount(() => {
  generation += 1
})

onMounted(() => {
  void loadCourseOptions()
  void loadComments()
})
</script>

<template>
  <main class="page-stack lecturer-comments">
    <header class="page-heading">
      <div class="page-heading-copy">
        <h1>评价与回复管理</h1>
        <p class="muted">仅展示本人课程下的评价与多层回复；本人课程回复将自动标注“讲师回复”。</p>
      </div>
      <div class="page-actions">
        <el-button :loading="loading" @click="loadComments">刷新</el-button>
      </div>
    </header>

    <p class="sr-only" role="status" aria-live="polite">{{ statusText }}</p>

    <section class="ui-card" aria-label="评价筛选">
      <el-form class="ui-card-b ui-fbar" @submit.prevent="applyFilters">
        <div class="ui-fi">
          课程
          <el-select v-model="filters.courseId" clearable placeholder="全部本人课程" style="width: 240px" @change="applyFilters">
            <el-option v-for="course in courseOptions" :key="course.id" :label="course.title" :value="course.id" />
          </el-select>
        </div>
        <div class="ui-fi">
          回复状态
          <el-radio-group v-model="filters.replied" @change="applyFilters">
            <el-radio-button value="all">全部</el-radio-button>
            <el-radio-button value="false">待回复</el-radio-button>
            <el-radio-button value="true">已回复</el-radio-button>
          </el-radio-group>
        </div>
        <span class="ui-sp"></span>
        <el-button :disabled="loading" @click="resetFilters">重置</el-button>
        <el-button type="primary" native-type="submit" :loading="loading">筛选</el-button>
      </el-form>
    </section>

    <el-alert
      v-if="errorMessage"
      type="error"
      :closable="false"
      show-icon
      title="操作失败"
      :description="errorMessage"
    />

    <section class="ui-card" aria-label="本人课程评价列表">
      <div class="ui-card-h">
        <h2>评价列表</h2>
        <span class="ui-meta">共 {{ data?.total ?? 0 }} 条</span>
      </div>

      <div v-if="loading && !data" class="ui-card-b">
        <el-skeleton :rows="5" animated />
      </div>
      <div v-else-if="!data || data.items.length === 0" class="ui-empty">
        暂无符合条件的课程评价。
      </div>
      <div v-else class="comment-list">
        <article v-for="item in data.items" :key="item.id" class="ui-cmt">
          <div class="ui-hd">
            <div class="who">
              <strong>{{ item.user.displayName }}</strong>
              <span class="ui-meta">课程：{{ item.course.title }}</span>
              <span v-if="item.rating !== null && item.rating !== undefined" class="ui-meta">评分：{{ item.rating }} 分</span>
              <time class="ui-meta" :datetime="item.createdAt">{{ formatTime(item.createdAt) }}</time>
            </div>
            <span class="ui-sp"></span>
            <el-tag size="small" :type="item.moderationStatus === 'HIDDEN' ? 'danger' : 'success'">
              {{ item.moderationStatus === 'HIDDEN' ? '已隐藏' : '公开' }}
            </el-tag>
          </div>

          <p class="ui-tx">{{ item.content }}</p>

          <div v-if="item.replies.length" class="reply-wrap">
            <CommentReplyTree
              :replies="item.replies"
              :lecturer-id="userStore.user?.id || ''"
              :can-reply="canReplyItem(item)"
              :replying-id="replyingId"
              :reply-submitting="replySubmitting"
              @start-reply="startReply"
              @submit-reply="submitReply"
              @cancel-reply="cancelReply"
            />
          </div>

          <div class="ui-ft">
            <template v-if="canReplyItem(item) && replyingId === item.id">
              <CommentReplyForm
                class="reply-form"
                :submitting="replySubmitting"
                @submit="submitReply(item.id, $event)"
                @cancel="cancelReply"
              />
            </template>
            <template v-else-if="canReplyItem(item)">
              <button type="button" class="ui-btn link" @click="startReply(item.id)">回复评价</button>
              <span class="ui-meta">{{ countReplies(item.replies) }} 条回复</span>
            </template>
            <span v-else class="ui-meta">该评价已被管理员隐藏，暂不可公开回复。</span>
          </div>
        </article>
      </div>

      <div v-if="data && data.total > 0" class="ui-pager">
        <span class="ui-meta">第 {{ page }} / {{ Math.max(data.totalPages, 1) }} 页</span>
        <div class="ui-pg">
          <button type="button" class="ui-btn sm" :disabled="loading || page <= 1" @click="changePage(page - 1)">上一页</button>
          <button type="button" class="ui-btn sm" :disabled="loading || page >= data.totalPages" @click="changePage(page + 1)">下一页</button>
        </div>
      </div>
    </section>
  </main>
</template>

<style scoped>
.lecturer-comments {
  min-width: 0;
}

.who {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 10px;
}

.ui-tx {
  margin: 8px 0;
  white-space: pre-wrap;
  overflow-wrap: anywhere;
}

.reply-wrap {
  margin: 8px 0;
}

.reply-form {
  flex: 1;
  min-width: 0;
}
</style>
