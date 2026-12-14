import { json, request } from './client'
import type {
  Board,
  BoardFilters,
  ColumnKey,
  JobCreate,
  JobDetail,
  JobPage,
  JobStatus,
  Note,
  Source,
  AiStatus,
  SyncRun,
  Update,
  UpdateCategory,
  Verdict,
} from './types'

function boardQuery(filters: BoardFilters, extra: Record<string, string> = {}): string {
  const params = new URLSearchParams(extra)
  if (filters.source) params.set('source', filters.source)
  if (filters.q.trim()) params.set('q', filters.q.trim())
  params.set('verdict', filters.verdict)
  if (filters.show_old_rejected) params.set('show_old_rejected', 'true')
  const query = params.toString()
  return query ? `?${query}` : ''
}

export const api = {
  board: (filters: BoardFilters) => request<Board>(`/api/board${boardQuery(filters)}`),

  boardColumnPage: (filters: BoardFilters, column: ColumnKey, page: number) =>
    request<Board>(`/api/board${boardQuery(filters, { column, page: String(page) })}`),

  sources: () => request<Source[]>('/api/sources'),

  job: (id: number) => request<JobDetail>(`/api/jobs/${id}`),

  createJob: (data: JobCreate) =>
    request<JobDetail>('/api/jobs', { method: 'POST', ...json(data) }),

  setStatus: (id: number, status: JobStatus) =>
    request<JobDetail>(`/api/jobs/${id}`, { method: 'PATCH', ...json({ status }) }),

  deleteJob: (id: number) => request<void>(`/api/jobs/${id}`, { method: 'DELETE' }),

  setFavorite: (id: number, favorite: boolean) =>
    request<void>(`/api/jobs/${id}/favorite`, { method: favorite ? 'PUT' : 'DELETE' }),

  addNote: (jobId: number, body: string) =>
    request<Note>(`/api/jobs/${jobId}/notes`, { method: 'POST', ...json({ body }) }),

  deleteNote: (id: number) => request<void>(`/api/notes/${id}`, { method: 'DELETE' }),

  setVerdictOverride: (id: number, verdict_override: Verdict | null) =>
    request<JobDetail>(`/api/jobs/${id}`, { method: 'PATCH', ...json({ verdict_override }) }),

  sync: () => request<SyncRun[]>('/api/sync', { method: 'POST' }),

  syncRuns: () => request<SyncRun[]>('/api/sync/runs'),

  aiStatus: () => request<AiStatus>('/api/triage/ai'),

  startAi: () => request<AiStatus>('/api/triage/ai', { method: 'POST' }),

  jobs: (params: { status?: JobStatus; q?: string }) => {
    const query = new URLSearchParams()
    if (params.status) query.set('status', params.status)
    if (params.q?.trim()) query.set('q', params.q.trim())
    return request<JobPage>(`/api/jobs?${query.toString()}`)
  },

  updates: () => request<Update[]>('/api/updates'),

  updatesCount: () => request<{ pending: number }>('/api/updates/count'),

  acceptUpdate: (id: number) => request<Update>(`/api/updates/${id}/accept`, { method: 'POST' }),

  dismissUpdate: (id: number) => request<Update>(`/api/updates/${id}/dismiss`, { method: 'POST' }),

  editUpdate: (id: number, change: { job_id?: number; category?: UpdateCategory }) =>
    request<Update>(`/api/updates/${id}`, { method: 'PATCH', ...json(change) }),

  rerunTriage: () => request<{ jobs_triaged: number }>('/api/triage/rerun', { method: 'POST' }),
}
