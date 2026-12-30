import type { CommentReply, CommentUser } from '@/api/comment-types'

export interface AdminCommentItem {
  id: string
  course: { id: string; title: string }
  user: CommentUser
  rating?: number | null
  content: string
  replies?: CommentReply[]
  moderationStatus: 'VISIBLE' | 'HIDDEN'
  moderationVersion: number
  version: number
  createdAt: string
}

export interface AdminCommentListData {
  items: AdminCommentItem[]
  total: number
  page: number
  pageSize: number
  totalPages: number
}

export interface AdminCommentQuery {
  keyword?: string
  courseId?: string
  moderationStatus?: 'VISIBLE' | 'HIDDEN'
  createdFrom?: string
  createdTo?: string
  page?: number
  pageSize?: number
}

export interface ModerationPayload {
  action: 'HIDE' | 'RESTORE'
  reason: string
  version: number
}

export interface ModerationResult {
  moderationStatus: 'VISIBLE' | 'HIDDEN'
  moderationVersion: number
}
