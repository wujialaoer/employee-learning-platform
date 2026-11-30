export interface RatingSummary {
  averageRating: number | null
  ratingCount: number
  ratingDistribution: Record<string, number>
}

export interface RatingData {
  summary: RatingSummary
  myRating: number | null
}
