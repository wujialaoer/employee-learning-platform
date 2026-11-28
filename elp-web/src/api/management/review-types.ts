export interface ManagementReviewReply {
  content: string
  version: number
  repliedAt: string
}

export interface ManagementReviewItem {
  id: string
  course: { id: string; title: string }
  user: { id: string; displayName: string }
  rating: number
  content: string
  moderationStatus: 'VISIBLE' | 'HIDDEN'
  version: number
  reply: ManagementReviewReply | null
  createdAt: string
}

export interface ManagementReviewListData {
  items: ManagementReviewItem[]
  total: number
  page: number
  pageSize: number
  totalPages: number
}

export interface ManagementReviewQuery {
  courseId?: string
  rating?: number
  replied?: boolean
  createdFrom?: string
  createdTo?: string
  page?: number
  pageSize?: number
}
