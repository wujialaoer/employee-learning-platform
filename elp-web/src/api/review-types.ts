export interface ReviewUser {
  id: string
  displayName: string
}

export interface ReviewReply {
  content: string
  repliedAt: string
}

export interface ReviewItem {
  id: string
  user: ReviewUser
  rating: number
  content: string
  reply: ReviewReply | null
  createdAt: string
  moderationStatus: 'VISIBLE' | 'HIDDEN'
}

export interface ReviewSummary {
  averageRating: number | null
  reviewCount: number
  ratingDistribution: Record<string, number>
}

export interface ReviewListData {
  summary: ReviewSummary
  myReview: ReviewItem | null
  items: ReviewItem[]
  total: number
  page: number
  pageSize: number
  totalPages: number
}

export interface CreateReviewPayload {
  rating: number
  content: string
}
