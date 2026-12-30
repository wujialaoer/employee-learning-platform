import type { CategoryRef, CourseStatus } from '@/api/management/types'

export interface LecturerRef {
  id: string
  displayName: string
}

export interface StatisticsMetrics {
  learnerCount: number
  learningSessionCount: number
  inProgressLearnerCount: number
  completedLearnerCount: number
  completedVideoCount: number
  ratingCount: number
  averageRating: number | null
}

export interface LearningStatusDistribution {
  notStartedCount: number
  inProgressCount: number
  completedCount: number
}

export interface CourseStatisticsItem {
  courseId: string
  courseTitle: string
  category: CategoryRef
  status: CourseStatus
  lecturer: LecturerRef
  learnerCount: number
  learningSessionCount: number
  inProgressLearnerCount: number
  completedLearnerCount: number
  completedVideoCount: number
  ratingCount: number
  averageRating: number | null
}

export interface StatisticsOverviewData {
  scope: 'OWN_COURSES' | 'ALL_COURSES'
  dateRange: { from: string | null; to: string }
  metrics: StatisticsMetrics
  learningStatusDistribution: LearningStatusDistribution
  commentSummary: { visibleCount: number; hiddenCount: number }
}

export type StatisticsRange = '30d' | '90d' | 'all'

export interface StatisticsQuery {
  range?: StatisticsRange
  dateFrom?: string
  dateTo?: string
  courseId?: string
  categoryId?: string
  lecturerId?: string
}
