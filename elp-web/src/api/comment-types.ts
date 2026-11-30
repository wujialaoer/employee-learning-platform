export interface CommentUser {
  id: string
  displayName: string
}

export interface CommentReply {
  id: string
  user: CommentUser
  content: string
  createdAt: string
}

export interface CommentItem {
  id: string
  user: CommentUser
  content: string
  replies: CommentReply[]
  createdAt: string
  moderationStatus: 'VISIBLE' | 'HIDDEN'
}

export interface CommentListData {
  items: CommentItem[]
  total: number
  page: number
  pageSize: number
  totalPages: number
}

export interface CreateCommentPayload {
  content: string
}
