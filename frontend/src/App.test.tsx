import { screen, waitFor, within } from '@testing-library/react'
import { describe, expect, test } from 'vitest'
import { SOURCES, board, card, fakeApi, jobDetail, jsonResponse } from './test/fakeApi'
import { renderApp } from './test/render'
import type { Update } from './api/types'

const column = (name: string) => screen.getByRole('region', { name })

describe('board', () => {
  test('draws the columns, totals and cards the API sends', async () => {
    fakeApi({
      'GET /api/board': () =>
        jsonResponse(
          board({
            found: [card({ verdict: 'go_caveats', caveat: 'Pede diploma em TI', match: 88 })],
            applied: [card({ id: 2, title: 'Payroll Specialist', days_since_applied: 3 })],
          }),
        ),
      'GET /api/sources': () => jsonResponse(SOURCES),
    })
    renderApp()

    const found = await screen.findByRole('region', { name: 'Vagas encontradas' })
    expect(within(found).getByText('Treasury Analyst')).toBeInTheDocument()
    expect(within(found).getByText(/Pede diploma em TI/)).toBeInTheDocument()
    expect(within(found).getByTitle(/88% dos requisitos obrigatórios/)).toBeInTheDocument()
    expect(within(column('Aplicações')).getByText('aplicada há 3 dias')).toBeInTheDocument()
    expect(within(column('Entrevista')).getByText('Nenhuma entrevista marcada')).toBeInTheDocument()
  })

  test('the verdict dropdown asks the API for those verdicts only', async () => {
    const calls = fakeApi({
      'GET /api/board': () => jsonResponse(board({ found: [card()] })),
      'GET /api/sources': () => jsonResponse(SOURCES),
    })
    const { user } = renderApp()

    const select = await screen.findByRole('combobox', { name: 'Filtrar por veredito' })
    expect(select).toHaveValue('go')
    expect(
      within(select)
        .getAllByRole('option')
        .map((o) => o.textContent),
    ).toEqual(['GO', 'GO com ressalvas', 'NO-GO'])
    await user.selectOptions(select, 'NO-GO')

    await waitFor(() => expect(calls.some((c) => c.path === '/api/board?verdict=no_go')).toBe(true))
  })

  test('"Mover para" sends the new status and the card stays moved', async () => {
    let moved = false
    const calls = fakeApi({
      'GET /api/board': () =>
        jsonResponse(
          moved ? board({ applied: [card({ status: 'applied' })] }) : board({ found: [card()] }),
        ),
      'GET /api/sources': () => jsonResponse(SOURCES),
      'PATCH /api/jobs/1': () => {
        moved = true
        return jsonResponse(jobDetail({ status: 'applied' }))
      },
    })
    const { user } = renderApp()

    await user.click(await screen.findByRole('button', { name: 'Mover Treasury Analyst para' }))
    await user.click(await screen.findByRole('menuitem', { name: 'Aplicações' }))

    await waitFor(() =>
      expect(within(column('Aplicações')).getByText('Treasury Analyst')).toBeInTheDocument(),
    )
    expect(calls).toContainEqual({
      method: 'PATCH',
      path: '/api/jobs/1',
      body: { status: 'applied' },
    })
  })

  test('when the API refuses a move, the card goes back and the reason shows', async () => {
    fakeApi({
      'GET /api/board': () => jsonResponse(board({ found: [card()] })),
      'GET /api/sources': () => jsonResponse(SOURCES),
      'PATCH /api/jobs/1': () =>
        jsonResponse({ detail: [{ field: 'status', message: 'Mudança não permitida' }] }, 422),
    })
    const { user } = renderApp()

    await user.click(await screen.findByRole('button', { name: 'Mover Treasury Analyst para' }))
    await user.click(await screen.findByRole('menuitem', { name: 'Rejeitadas' }))

    expect(await screen.findByText('Não deu para mover: Mudança não permitida')).toBeInTheDocument()
    await waitFor(() =>
      expect(within(column('Vagas encontradas')).getByText('Treasury Analyst')).toBeInTheDocument(),
    )
  })

  test('shows a retry when the backend is down', async () => {
    fakeApi({
      'GET /api/board': () => jsonResponse({ detail: [{ field: null, message: 'Erro' }] }, 503),
      'GET /api/sources': () => jsonResponse(SOURCES),
    })
    renderApp()

    expect(await screen.findByText(/Não deu para carregar o quadro/)).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Tentar de novo' })).toBeInTheDocument()
  })
})

describe('new job form', () => {
  test('shows the messages the API sends next to each field', async () => {
    const calls = fakeApi({
      'GET /api/board': () => jsonResponse(board({})),
      'GET /api/sources': () => jsonResponse(SOURCES),
      'POST /api/jobs': () =>
        jsonResponse(
          {
            detail: [
              { field: 'title', message: 'Não pode ficar vazio' },
              { field: 'url', message: 'Link inválido' },
            ],
          },
          422,
        ),
    })
    const { user } = renderApp()

    // The toolbar button (the desktop icon of the same name opens on double click).
    const buttons = await screen.findAllByRole('button', { name: 'Nova vaga' })
    await user.click(buttons.find((b) => !b.title)!)
    const dialog = await screen.findByRole('dialog', { name: 'Nova vaga' })
    await user.type(within(dialog).getByLabelText('Link do anúncio'), 'não é link')
    await user.click(within(dialog).getByRole('button', { name: 'Salvar' }))

    expect(await within(dialog).findByText('Link inválido')).toBeInTheDocument()
    expect(within(dialog).getByLabelText('Cargo')).toHaveAccessibleDescription(
      'Não pode ficar vazio',
    )
    expect(calls.find((c) => c.method === 'POST')?.body).toMatchObject({ url: 'não é link' })
  })
})

describe('job detail', () => {
  test('opens from the card and adds a note', async () => {
    let notes = jobDetail().notes
    const calls = fakeApi({
      'GET /api/board': () => jsonResponse(board({ found: [card()] })),
      'GET /api/sources': () => jsonResponse(SOURCES),
      'GET /api/jobs/1': () => jsonResponse(jobDetail({ notes })),
      'POST /api/jobs/1/notes': () => {
        notes = [{ id: 9, job_id: 1, body: 'CV enviado', created_at: '2026-12-06T10:00:00Z' }]
        return jsonResponse(notes[0], 201)
      },
    })
    const { user } = renderApp()

    await user.click(await screen.findByRole('button', { name: 'Treasury Analyst, Wise' }))
    const dialog = await screen.findByRole('dialog', { name: 'Treasury Analyst' })
    await user.type(within(dialog).getByLabelText('Nova nota'), 'CV enviado')
    await user.click(within(dialog).getByRole('button', { name: 'Adicionar nota' }))

    expect(await within(dialog).findByText('CV enviado', { selector: 'p' })).toBeInTheDocument()
    expect(calls).toContainEqual({
      method: 'POST',
      path: '/api/jobs/1/notes',
      body: { body: 'CV enviado' },
    })
  })
})

describe('sync', () => {
  test('"Buscar agora" runs the sources and shows the totals', async () => {
    let release: () => void = () => {}
    const calls = fakeApi({
      'GET /api/board': () => jsonResponse(board({})),
      'GET /api/sources': () => jsonResponse(SOURCES),
      'POST /api/sync': () =>
        new Promise((resolve) => {
          release = () =>
            resolve(
              jsonResponse([
                {
                  id: 1,
                  source: 'himalayas',
                  started_at: '2026-12-06T10:00:00Z',
                  finished_at: '2026-12-06T10:01:00Z',
                  items_read: 40,
                  jobs_created: 3,
                  jobs_skipped: 37,
                  error: null,
                },
              ]),
            )
        }),
    })
    const { user } = renderApp()

    await user.click(await screen.findByRole('button', { name: 'Buscar agora' }))
    expect(await screen.findByRole('progressbar', { name: 'Buscando vagas' })).toBeInTheDocument()
    release()

    expect(await screen.findByText('40 itens lidos, 3 vagas novas')).toBeInTheDocument()
    expect(screen.queryByRole('progressbar')).not.toBeInTheDocument()
    expect(calls.filter((c) => c.path.startsWith('/api/board')).length).toBeGreaterThan(1)
  })

  test('a failed source shows in the history', async () => {
    fakeApi({
      'GET /api/board': () => jsonResponse(board({})),
      'GET /api/sources': () => jsonResponse(SOURCES),
      'GET /api/sync/runs': () =>
        jsonResponse([
          {
            id: 2,
            source: 'himalayas',
            started_at: '2026-12-06T10:00:00Z',
            finished_at: '2026-12-06T10:00:05Z',
            items_read: 0,
            jobs_created: 0,
            jobs_skipped: 0,
            error: 'HTTPStatusError: 503',
          },
        ]),
    })
    const { user } = renderApp()

    await user.dblClick(await screen.findByRole('button', { name: 'Coletas' }))
    const dialog = await screen.findByRole('dialog', { name: 'Coletas' })
    expect(await within(dialog).findByText('Erro: HTTPStatusError: 503')).toBeInTheDocument()
  })
})

describe('verdict override', () => {
  test('picking a verdict saves the override and shows the Himalayas credit', async () => {
    const calls = fakeApi({
      'GET /api/board': () => jsonResponse(board({ found: [card({ source: 'himalayas' })] })),
      'GET /api/sources': () => jsonResponse(SOURCES),
      'GET /api/jobs/1': () => jsonResponse(jobDetail({ source: 'himalayas', verdict: 'no_go' })),
      'PATCH /api/jobs/1': () =>
        jsonResponse(jobDetail({ source: 'himalayas', verdict: 'no_go', verdict_override: 'go' })),
    })
    const { user } = renderApp()

    await user.click(await screen.findByText('Treasury Analyst'))
    const dialog = await screen.findByRole('dialog')
    expect(within(dialog).getByRole('link', { name: 'Himalayas' })).toHaveAttribute(
      'href',
      'https://himalayas.app',
    )
    await user.selectOptions(within(dialog).getByLabelText('Veredito'), 'go')
    await waitFor(() =>
      expect(calls).toContainEqual({
        method: 'PATCH',
        path: '/api/jobs/1',
        body: { verdict_override: 'go' },
      }),
    )
  })
})

describe('Claude analysis', () => {
  test('the detail lists each requirement and what does not count', async () => {
    fakeApi({
      'GET /api/board': () => jsonResponse(board({ found: [card({ source: 'himalayas' })] })),
      'GET /api/sources': () => jsonResponse(SOURCES),
      'GET /api/jobs/1': () =>
        jsonResponse(
          jobDetail({
            source: 'himalayas',
            verdict: 'go_caveats',
            ai_verdict: 'go_caveats',
            ai_coverage: 83,
            ai_summary: 'Bom encaixe em tesouraria.',
            ai_model: 'claude-haiku-5-5',
            ai_checked_at: '2026-12-06T10:00:00Z',
            ai_requirements: [
              {
                text: 'Cash forecasting',
                kind: 'skill',
                required: true,
                status: 'met',
                evidence: 'Chefe de tesouraria por 2 anos',
              },
              { text: 'Kyriba', kind: 'tool', required: true, status: 'missing', evidence: '' },
              {
                text: 'Spanish',
                kind: 'language',
                required: false,
                status: 'missing',
                evidence: '',
              },
            ],
          }),
        ),
    })
    const { user } = renderApp()

    await user.click(await screen.findByText('Treasury Analyst'))
    const dialog = await screen.findByRole('dialog')
    expect(within(dialog).getByText('83% dos requisitos')).toBeInTheDocument()
    expect(within(dialog).getByText('Chefe de tesouraria por 2 anos')).toBeInTheDocument()
    expect(within(dialog).getByText(/ferramenta, não conta/)).toBeInTheDocument()
    expect(within(dialog).getByText('Desejáveis')).toBeInTheDocument()
  })

  test('Coletas starts the analysis of the waiting jobs', async () => {
    let started = false
    const calls = fakeApi({
      'GET /api/board': () => jsonResponse(board({})),
      'GET /api/sources': () => jsonResponse(SOURCES),
      'GET /api/sync/runs': () => jsonResponse([]),
      'GET /api/triage/ai': () =>
        jsonResponse({
          enabled: true,
          model: 'claude-haiku-5-5',
          running: started,
          pending: 12,
          analyzed: 0,
          failed: 0,
          last_error: null,
        }),
      'POST /api/triage/ai': () => {
        started = true
        return jsonResponse(
          {
            enabled: true,
            model: 'claude-haiku-5-5',
            running: true,
            pending: 12,
            analyzed: 0,
            failed: 0,
            last_error: null,
          },
          202,
        )
      },
    })
    const { user } = renderApp()

    await user.dblClick(await screen.findByRole('button', { name: 'Coletas' }))
    const dialog = await screen.findByRole('dialog', { name: 'Coletas' })
    expect(await within(dialog).findByText(/12 vagas aguardando/)).toBeInTheDocument()
    await user.click(within(dialog).getByRole('button', { name: 'Analisar agora' }))
    expect(await within(dialog).findByText(/analisando… 0 prontas, 12 na fila/)).toBeInTheDocument()
    expect(calls.some((c) => c.method === 'POST' && c.path === '/api/triage/ai')).toBe(true)
  })
})

describe('updates', () => {
  const reply = (overrides: Partial<Update> = {}): Update => ({
    id: 7,
    gmail_message_id: 'abc',
    gmail_url: 'https://mail.google.com/mail/u/0/#all/abc',
    received_at: '2026-12-09T09:11:17Z',
    sender: 'PostHog Hiring Team <no-reply@ashbyhq.com>',
    subject: 'Your PostHog application',
    snippet: "Unfortunately, we won't be progressing with your application.",
    category: 'rejection',
    suggested_status: 'rejected',
    state: 'pending',
    job: { id: 3, title: 'Technical Support Engineer', company: 'PostHog', status: 'applied' },
    ...overrides,
  })

  test('the icon shows the count and Aceitar moves the job', async () => {
    let pending = [reply()]
    const calls = fakeApi({
      'GET /api/board': () => jsonResponse(board({})),
      'GET /api/sources': () => jsonResponse(SOURCES),
      'GET /api/updates/count': () => jsonResponse({ pending: pending.length }),
      'GET /api/updates': () => jsonResponse(pending),
      'POST /api/updates/7/accept': () => {
        pending = []
        return jsonResponse(reply({ state: 'accepted' }))
      },
    })
    const { user } = renderApp()

    const icon = await screen.findByRole('button', { name: /Atualizações/ })
    await waitFor(() => expect(within(icon).getByText('1')).toBeInTheDocument())
    await user.dblClick(icon)

    const item = await screen.findByRole('listitem', { name: 'Your PostHog application' })
    expect(within(item).getByText('Recusa', { selector: 'span' })).toBeInTheDocument()
    expect(within(item).getByText(/Technical Support Engineer · PostHog/)).toBeInTheDocument()
    await user.click(within(item).getByRole('button', { name: 'Aceitar: Mover para Recusada' }))

    await waitFor(() =>
      expect(calls.some((c) => c.method === 'POST' && c.path === '/api/updates/7/accept')).toBe(
        true,
      ),
    )
    expect(await screen.findByText(/Nenhuma resposta para revisar/)).toBeInTheDocument()
  })

  test('a reply without a job is linked before it can be accepted', async () => {
    let current = reply({
      sender: 'Quality Digital <no-reply@gupy.com.br>',
      subject: 'Banco Quality Digital',
      job: null,
    })
    const calls = fakeApi({
      'GET /api/board': () => jsonResponse(board({})),
      'GET /api/sources': () => jsonResponse(SOURCES),
      'GET /api/updates/count': () => jsonResponse({ pending: 1 }),
      'GET /api/updates': () => jsonResponse([current]),
      'GET /api/jobs': () =>
        jsonResponse({
          items: [{ id: 9, title: 'Dev Jr Golang', company: 'Quality Digital', status: 'applied' }],
          total: 1,
          page: 1,
          page_size: 50,
        }),
      'PATCH /api/updates/7': () => {
        current = reply({
          ...current,
          job: { id: 9, title: 'Dev Jr Golang', company: 'Quality Digital', status: 'applied' },
        })
        return jsonResponse(current)
      },
    })
    const { user } = renderApp()
    await user.dblClick(await screen.findByRole('button', { name: /Atualizações/ }))

    const item = await screen.findByRole('listitem', { name: 'Banco Quality Digital' })
    expect(within(item).getByRole('button', { name: /Aceitar/ })).toBeDisabled()
    expect(within(item).getByRole('textbox')).toHaveValue('Quality Digital')
    const select = within(item).getByRole('combobox', { name: 'Vaga' })
    await waitFor(() => expect(within(select).getAllByRole('option')).toHaveLength(2))
    await user.selectOptions(select, '9')
    await user.click(within(item).getByRole('button', { name: 'Vincular' }))

    await waitFor(() =>
      expect(calls.find((c) => c.method === 'PATCH')?.body).toEqual({ job_id: 9 }),
    )
    await waitFor(() => expect(within(item).getByRole('button', { name: /Aceitar/ })).toBeEnabled())
  })
})
