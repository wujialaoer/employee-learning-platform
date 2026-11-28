export interface ApiEnvelope<T> {
  code: string
  message: string
  data: T
  requestId: string
}

export interface ApiErrorBody {
  code: string
  message: string
  data?: unknown
  errors?: Array<{ field?: string; message: string }>
  requestId?: string
}

export interface HealthData {
  status: 'UP' | 'DOWN'
  database: 'UP' | 'DOWN'
  objectStorage: 'UP' | 'DOWN'
}
