export interface QuizSummary { id: string; title: string; enabled: boolean }

export type CourseSort = 'latest' | 'recentlyLearned' | 'rating'
export type LearningAction = 'START' | 'CONTINUE' | 'REVIEW'

export interface CategorySummary {
  id: string
  name: string
}

export interface LecturerSummary {
  id: string
  displayName: string
}

export interface CourseCoverData {
  status: 'PENDING' | 'READY' | 'PLACEHOLDER'
  url: string | null
}

export interface LearningSummary {
  status: 'NOT_STARTED' | 'IN_PROGRESS' | 'COMPLETED'
  completedVideoCount: number
  totalVideoCount: number
  lastLearnedAt: string | null
  nextVideoId: string | null
  action: LearningAction
}

export interface LearnerCapabilities {
  canLearn: boolean
  canViewDetail: boolean
  canRate: boolean
  canComment: boolean
  canTakeQuiz: boolean
}

export interface CourseCatalogItem {
  id: string
  title: string
  sensitivity: 'NORMAL' | 'SENSITIVE'
  summary: string
  category: CategorySummary
  lecturer: LecturerSummary
  cover: CourseCoverData
  videoCount: number
  totalDurationSec: number
  learnerCount: number
  averageRating: number | null
  ratingCount: number
  quizEnabled: boolean
  learning: LearningSummary
  learningAssist: { status: 'DISABLED' | 'PENDING' | 'PROCESSING' | 'READY' | 'EMPTY' | 'FAILED' }
  capabilities: LearnerCapabilities
}

export interface CourseListData {
  items: CourseCatalogItem[]
  total: number
  page: number
  pageSize: number
  totalPages: number
}

export interface CourseListQuery {
  keyword?: string
  categoryId?: string
  sort?: CourseSort
  page?: number
  pageSize?: number
}

export interface CourseDetailHeader {
  id: string
  title: string
  sensitivity: 'NORMAL' | 'SENSITIVE'
  summary: string
  category: CategorySummary
  lecturer: LecturerSummary
  cover: CourseCoverData
  videoCount: number
  totalDurationSec: number
  learnerCount: number
  averageRating: number | null
  ratingCount: number
  publishedAt: string
}

export interface CourseVideoDirectoryItem {
  id: string
  title: string
  durationSec: number
  sortOrder: number
  status: 'NOT_STARTED' | 'IN_PROGRESS' | 'COMPLETED'
  lastPositionSec: number
}

export interface CourseChapterDirectoryItem {
  id: string
  title: string
  sortOrder: number
  videos: CourseVideoDirectoryItem[]
}

export interface CourseDetailData {
  course: CourseDetailHeader
  learning: LearningSummary
  chapters: CourseChapterDirectoryItem[]
  quiz: QuizSummary | null
  learningAssist: { status: 'DISABLED' | 'PENDING' | 'PROCESSING' | 'READY' | 'EMPTY' | 'FAILED' }
  viewerCapabilities: {
    canLearn: boolean
    canRate: boolean
    canComment: boolean
    canReplyComments: boolean
    canTakeQuiz: boolean
    canManageCourse: boolean
  }
}
