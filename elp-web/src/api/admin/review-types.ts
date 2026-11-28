export interface AdminReviewItem {
  id: string
  course: { id: string; title: string }
  user: { id: string; displayName: string }
  rating: number
  content: string
  moderationStatus: 'VISIBLE' | 'HIDDEN'
  moderationVersion: number
  version: number
  createdAt: string
}

export interface AdminReviewListData {
  items: AdminReviewItem[]
  total: number
  page: number
  pageSize: number
  totalPages: number
}

export interface AdminReviewQuery {
  keyword?: string
  courseId?: string
  rating?: number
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
