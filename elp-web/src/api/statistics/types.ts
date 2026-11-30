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

export interface CourseRanking {
  courseId: string
  courseTitle: string
  lecturer: LecturerRef
  learnerCount: number
  inProgressLearnerCount: number
  completedLearnerCount: number
  completedVideoCount: number
  ratingCount: number
  averageRating: number | null
}

export interface CompletedCourseComparison {
  courseId: string
  courseTitle: string
  completedLearnerCount: number
  previousCompletedLearnerCount: number
}

export interface StatisticsOverviewData {
  scope: 'OWN_COURSES' | 'ALL_COURSES'
  dateRange: { from: string; to: string }
  metrics: StatisticsMetrics
  learningStatusDistribution: LearningStatusDistribution
  courseRankings: CourseRanking[]
  completedCourseComparison: CompletedCourseComparison[]
  commentSummary: { visibleCount: number; hiddenCount: number }
}

export interface StatisticsTrendItem {
  date: string
  learnerCount: number
  learningSessionCount: number
  completedVideoCount: number
}

export interface StatisticsTrendData {
  items: StatisticsTrendItem[]
}

export interface StatisticsQuery {
  dateFrom?: string
  dateTo?: string
  courseId?: string
  categoryId?: string
  lecturerId?: string
}
