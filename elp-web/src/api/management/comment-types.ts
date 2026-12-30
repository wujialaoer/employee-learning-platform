import type { CommentReply, CommentUser } from '@/api/comment-types'

export interface ManagementCommentItem {
  id: string
  course: { id: string; title: string }
  user: CommentUser
  rating?: number | null
  content: string
  moderationStatus: 'VISIBLE' | 'HIDDEN'
  version: number
  replies: CommentReply[]
  createdAt: string
}

export interface ManagementCommentListData {
  items: ManagementCommentItem[]
  total: number
  page: number
  pageSize: number
  totalPages: number
}

export interface ManagementCommentQuery {
  courseId?: string
  replied?: boolean
  createdFrom?: string
  createdTo?: string
  page?: number
  pageSize?: number
}
