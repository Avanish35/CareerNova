export const careerPath = '/account/careers'
export const runsPath = '/recommendations/runs'

export type RunSummary = { id: string; created_at: string; catalogue_version: string; top_k: number }
export type Match = {
  career_id: string; title: string; description: string; rank: number; compatibility: number; coverage: number
}
export type Run = RunSummary & { results: Match[]; demonstration_catalogue: boolean }
export type ReportSummary = { id: string; created_at: string; prompt_version: string }
export type Citation = {
  citation_id: string; topic: string
  evidence: { title: string; publisher: string; source_url: string; verified_on: string; text: string }
}
export type Observation = { feature: string; student_value: number; demonstration_target: number }
export type CareerExplanation = Omit<Match, 'description'> & {
  status: 'grounded' | 'insufficient_evidence' | 'review_required'
  school_class: number | null; suitability: string | null
  match_factors: { dimension: string; compatibility: number; contribution: number }[]
  strengths: Observation[]; skill_gaps: Observation[]; uncertainties: string[]; citations: Citation[]
  roadmap: { stage: string; action: string; description: string; citation_id: string | null }[]
}
export type Report = ReportSummary & {
  catalogue_version: string; explanation_model: string | null; careers: CareerExplanation[]
}
