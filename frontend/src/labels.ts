// Display words only. Every rule (which column, which order, which dates) comes from the API.
import type { JobStatus, UpdateCategory, Verdict, VerdictFilter, WorkMode } from './api/types'

export const STATUS_LABEL: Record<JobStatus, string> = {
  new: 'Nova',
  applied: 'Aplicada',
  in_progress: 'Ativa',
  interviewing: 'Entrevista',
  offer: 'Oferta',
  rejected: 'Recusada',
  discarded: 'Arquivada',
}

/** Statuses a person can pick by hand; discarded goes through the trash. */
export const PICKABLE_STATUSES: JobStatus[] = [
  'new',
  'applied',
  'in_progress',
  'interviewing',
  'offer',
  'rejected',
]

export const VERDICT_LABEL: Record<Verdict, string> = {
  go: 'GO',
  go_caveats: 'GO com ressalvas',
  no_go: 'NO-GO',
  review: 'A revisar',
}

export const VERDICT_FILTERS: { value: VerdictFilter; label: string }[] = [
  { value: 'go', label: 'GO' },
  { value: 'go_caveats', label: 'GO com ressalvas' },
  { value: 'no_go', label: 'NO-GO' },
]

export const WORK_MODE_LABEL: Record<WorkMode, string> = {
  remote: 'Remota',
  hybrid: 'Híbrida',
  onsite: 'Presencial',
  unknown: 'Não informada',
}

const dateFormat = new Intl.DateTimeFormat('pt-BR', { day: '2-digit', month: 'short' })

export function shortDate(iso: string): string {
  return dateFormat.format(new Date(iso)).replace('.', '').replace(' de ', ' ')
}

export function daysLabel(days: number): string {
  if (days === 0) return 'hoje'
  return days === 1 ? 'há 1 dia' : `há ${days} dias`
}

export const CATEGORY_LABEL: Record<UpdateCategory, string> = {
  rejection: 'Recusa',
  interview: 'Entrevista',
  assessment: 'Teste técnico',
  received: 'Candidatura recebida',
  other: 'Outro',
}

/** Sources that are not job boards, for the Coletas table. */
export const RUN_LABEL: Record<string, string> = { gmail_updates: 'Respostas (Gmail)' }
