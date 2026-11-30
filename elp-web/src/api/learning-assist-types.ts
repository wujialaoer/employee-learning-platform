export type LearningAssistStatus =
  | 'DISABLED'
  | 'PENDING'
  | 'PROCESSING'
  | 'READY'
  | 'EMPTY'
  | 'FAILED'

export interface LearningAssistSource {
  chapterId: string
  videoId: string
  title: string
  startSec?: number
  endSec?: number
}

export interface LearningAssistQuestion {
  id: string
  question: string
  answer: string
  source: LearningAssistSource
}

export interface LearningAssistData {
  courseId: string
  status: LearningAssistStatus
  summary: string | null
  questions: LearningAssistQuestion[]
  disclaimer: string | null
  generatedAt: string | null
}
