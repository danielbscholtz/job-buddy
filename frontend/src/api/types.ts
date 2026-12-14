// Mirrors backend/app/schemas.py.

export type JobStatus =
  'new' | 'applied' | 'in_progress' | 'interviewing' | 'offer' | 'rejected' | 'discarded'

export type WorkMode = 'remote' | 'hybrid' | 'onsite' | 'unknown'
export type Verdict = 'go' | 'go_caveats' | 'no_go' | 'review'
export type ColumnKey = 'found' | 'applied' | 'active' | 'interview' | 'rejected'

export type BoardCard = {
  id: number
  title: string
  company: string
  source: string
  status: JobStatus
  verdict: Verdict
  caveat: string | null
  fit_score: number
  match: number | null
  published_at: string
  applied_at: string | null
  days_since_applied: number | null
  is_favorite: boolean
  has_pending_update: boolean
}

export type BoardColumn = {
  key: ColumnKey
  title: string
  drop_status: JobStatus
  total: number
  page: number
  page_size: number
  cards: BoardCard[]
}

export type Board = { columns: BoardColumn[] }

/** Which verdict Encontradas shows. Jobs still to review always show. */
export type VerdictFilter = 'go' | 'go_caveats' | 'no_go'

export type BoardFilters = {
  source: string
  q: string
  verdict: VerdictFilter
  show_old_rejected: boolean
}

export type Note = { id: number; job_id: number; body: string; created_at: string }

export type JobDetail = {
  id: number
  source: string
  title: string
  company: string
  location: string
  work_mode: WorkMode
  url: string
  salary_text: string | null
  description: string | null
  status: JobStatus
  published_at: string
  applied_at: string | null
  verdict: Verdict
  verdict_reasons: string[]
  fit_score: number
  verdict_override: Verdict | null
  is_favorite: boolean
  notes: Note[]
  track: string | null
  ai_verdict: Verdict | null
  ai_coverage: number | null
  ai_summary: string | null
  ai_requirements: AiRequirement[] | null
  ai_model: string | null
  ai_checked_at: string | null
  ai_error: string | null
}

export type AiRequirement = {
  text: string
  kind:
    'experience' | 'skill' | 'tool' | 'education' | 'certification' | 'language' | 'trait' | 'other'
  required: boolean
  status: 'met' | 'partial' | 'missing'
  evidence: string
}

export type AiStatus = {
  enabled: boolean
  model: string
  running: boolean
  pending: number
  analyzed: number
  failed: number
  last_error: string | null
}

export type JobCreate = {
  title: string
  company: string
  url: string
  location: string
  work_mode: WorkMode
}

export type Source = { key: string; label: string; active: boolean }

export type SyncRun = {
  id: number
  source: string
  started_at: string
  finished_at: string | null
  items_read: number
  jobs_created: number
  jobs_skipped: number
  error: string | null
}

export type UpdateCategory = 'rejection' | 'interview' | 'assessment' | 'received' | 'other'

/** A reply from a company, waiting for a decision on the Atualizações screen. */
export type Update = {
  id: number
  gmail_message_id: string
  gmail_url: string
  received_at: string
  sender: string
  subject: string
  snippet: string
  category: UpdateCategory
  suggested_status: JobStatus | null
  state: 'pending' | 'accepted' | 'dismissed'
  job: { id: number; title: string; company: string; status: JobStatus } | null
}

export type JobListItem = { id: number; title: string; company: string; status: JobStatus }

export type JobPage = { items: JobListItem[]; total: number; page: number; page_size: number }
