export interface QuizSummary { id: string; title: string; enabled: boolean }

export type CourseStatus = 'DRAFT' | 'PENDING_REVIEW' | 'PUBLISHED' | 'REJECTED' | 'OFFLINE'
export type CourseSensitivity = 'NORMAL' | 'SENSITIVE'
export type CoverStatus = 'PENDING' | 'READY' | 'PLACEHOLDER'

export interface LecturerRef {
  id: string
  displayName: string
}

export interface CategoryRef {
  id: string
  name: string
  enabled: boolean
}

export interface CategoryData extends CategoryRef {
  sortOrder: number
  courseCount: number
  version: number
  createdAt: string
}

export interface CourseCoverData {
  status: CoverStatus
  url: string | null
}

export interface CourseCapabilities {
  canEdit: boolean
  canSubmit: boolean
  canPreview: boolean
  canViewStats: boolean
  canManageQuiz: boolean
}

export interface ManagementCourseItem {
  courseId: string
  courseTitle: string
  status: CourseStatus
  sensitivity: CourseSensitivity
  category: CategoryRef
  lecturer: LecturerRef
  cover: CourseCoverData
  validVideoCount: number
  completedVideoRecordCount: number
  learnerCount: number
  submittedAt: string | null
  reviewedAt: string | null
  rejectionReason: string | null
  version: number
  updatedAt: string
  capabilities: CourseCapabilities
}

export interface CourseListData {
  items: ManagementCourseItem[]
  total: number
  page: number
  pageSize: number
  totalPages: number
}

export interface CourseDeleteData {
  courseId: string
  deleted: boolean
}

export interface DashboardSummaryData {
  courseCount: number
  draftCount: number
  pendingReviewCount: number
  publishedCount: number
  rejectedCount: number
  pendingReplyCount: number
}

export interface LecturerDashboardData {
  summary: DashboardSummaryData
  recentCourses: ManagementCourseItem[]
}

export interface CourseChapterItem {
  id: string
  title: string
  sortOrder: number
  enabled: boolean
  version: number
}

export interface CourseVideoItem {
  id: string
  chapterId: string
  title: string
  fileName: string
  sizeBytes: number
  durationSec: number | null
  width: number | null
  height: number | null
  status: 'UPLOADING' | 'PROCESSING' | 'READY' | 'FAILED'
  enabled: boolean
  sortOrder: number
  version: number
  failureReason: string | null
}

export interface CourseLearningAssistData {
  status: 'DISABLED' | 'PENDING' | 'PROCESSING' | 'READY' | 'EMPTY' | 'FAILED'
}

export interface CourseDetailData {
  id: string
  title: string
  categoryId: string
  category: CategoryRef
  summary: string
  sensitivity: CourseSensitivity
  lecturer: LecturerRef
  status: CourseStatus
  version: number
  rejectionReason: string | null
  cover: CourseCoverData
  chapters: CourseChapterItem[]
  videos: CourseVideoItem[]
  learningAssist: CourseLearningAssistData
  quiz: QuizSummary | null
  capabilities: CourseCapabilities
  submittedAt: string | null
  reviewedAt: string | null
  createdAt: string
  updatedAt: string
}

export interface CourseListQuery {
  keyword?: string
  categoryId?: string
  lecturerId?: string
  status?: CourseStatus
  submittedFrom?: string
  submittedTo?: string
  page?: number
  pageSize?: number
}

export interface CreateCoursePayload {
  title: string
  categoryId: string
  summary: string
  sensitivity: CourseSensitivity
  lecturerId?: string
}

export interface UpdateCoursePayload {
  title?: string
  categoryId?: string
  summary?: string
  sensitivity?: CourseSensitivity
  lecturerId?: string
  version: number
}

export interface CourseFormValue {
  title: string
  categoryId: string
  summary: string
  sensitivity: CourseSensitivity
  lecturerId: string
}
