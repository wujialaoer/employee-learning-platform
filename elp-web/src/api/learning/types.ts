import type { CourseCoverData, LearningAction } from '@/api/courses/types'

export interface ContinueLearningData {
  courseId: string
  courseTitle: string
  cover: CourseCoverData
  videoId: string
  videoTitle: string
  lastPositionSec: number
  action: LearningAction
}

export interface MyLearningItem {
  courseId: string
  courseTitle: string
  cover: CourseCoverData
  lecturer: { id: string; displayName: string }
  category: { id: string; name: string }
  sensitivity: 'NORMAL' | 'SENSITIVE'
  status: 'IN_PROGRESS' | 'COMPLETED'
  completedVideoCount: number
  totalVideoCount: number
  lastLearnedAt: string
  nextVideoId: string | null
  action: LearningAction
  learningAssist: { status: 'DISABLED' | 'PENDING' | 'PROCESSING' | 'READY' | 'EMPTY' | 'FAILED' }
}

export interface LearningSummaryData {
  learningCourseCount: number
  completedCourseCount: number
  completedVideoCount: number
}

export interface LearningDashboardData {
  user: { displayName: string }
  summary: LearningSummaryData
  continueLearning: ContinueLearningData | null
  recentCourses: MyLearningItem[]
}

export interface MyLearningQuery {
  tab?: 'learning' | 'completed'
  keyword?: string
  categoryId?: string
  page?: number
  pageSize?: number
}

export interface MyLearningListData {
  items: MyLearningItem[]
  total: number
  page: number
  pageSize: number
  totalPages: number
}
