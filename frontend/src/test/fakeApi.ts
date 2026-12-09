import { vi } from 'vitest'
import type { Board, BoardCard, BoardColumn, JobDetail } from '../api/types'

type Handler = (init: RequestInit | undefined, url: URL) => Response | Promise<Response>
export type Routes = Record<string, Handler>

export const jsonResponse = (body: unknown, status = 200) =>
  new Response(JSON.stringify(body), { status, headers: { 'Content-Type': 'application/json' } })

/** Stubs fetch with "METHOD /path" handlers and records every call. */
export function fakeApi(routes: Routes) {
  const calls: { method: string; path: string; body: unknown }[] = []
  const fetchMock = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
    const url = new URL(String(input), 'http://127.0.0.1')
    const method = init?.method ?? 'GET'
    calls.push({
      method,
      path: url.pathname + url.search,
      body: init?.body && JSON.parse(String(init.body)),
    })
    const handler = routes[`${method} ${url.pathname}`]
    if (!handler) return jsonResponse({ detail: [{ field: null, message: 'not mocked' }] }, 500)
    return handler(init, url)
  })
  vi.stubGlobal('fetch', fetchMock)
  return calls
}

export function card(overrides: Partial<BoardCard> = {}): BoardCard {
  return {
    id: 1,
    title: 'Treasury Analyst',
    company: 'Wise',
    source: 'manual',
    status: 'new',
    verdict: 'go',
    caveat: null,
    fit_score: 5,
    match: null,
    published_at: '2026-12-01T10:00:00Z',
    applied_at: null,
    days_since_applied: null,
    is_favorite: false,
    has_pending_update: false,
    ...overrides,
  }
}

const COLUMN_META: [BoardColumn['key'], string, BoardColumn['drop_status']][] = [
  ['found', 'Vagas encontradas', 'new'],
  ['applied', 'Aplicações', 'applied'],
  ['active', 'Aplicações ativas', 'in_progress'],
  ['interview', 'Entrevista', 'interviewing'],
  ['rejected', 'Rejeitadas', 'rejected'],
]

export function board(cards: Partial<Record<BoardColumn['key'], BoardCard[]>>): Board {
  return {
    columns: COLUMN_META.map(([key, title, drop_status]) => ({
      key,
      title,
      drop_status,
      total: cards[key]?.length ?? 0,
      page: 1,
      page_size: 50,
      cards: cards[key] ?? [],
    })),
  }
}

export function jobDetail(overrides: Partial<JobDetail> = {}): JobDetail {
  return {
    id: 1,
    source: 'manual',
    title: 'Treasury Analyst',
    company: 'Wise',
    location: 'Remoto',
    work_mode: 'remote',
    url: 'https://wise.jobs/1',
    salary_text: null,
    description: null,
    status: 'new',
    published_at: '2026-12-01T10:00:00Z',
    applied_at: null,
    verdict: 'go',
    verdict_reasons: [],
    fit_score: 5,
    verdict_override: null,
    is_favorite: false,
    notes: [],
    track: null,
    ai_verdict: null,
    ai_coverage: null,
    ai_summary: null,
    ai_requirements: null,
    ai_model: null,
    ai_checked_at: null,
    ai_error: null,
    ...overrides,
  }
}

export const SOURCES = [
  { key: 'manual', label: 'Cadastro manual', active: true },
  { key: 'himalayas', label: 'Himalayas', active: true },
]
