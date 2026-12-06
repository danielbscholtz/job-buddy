import { screen, waitFor, within } from '@testing-library/react'
import { describe, expect, test } from 'vitest'
import { SOURCES, board, card, fakeApi, jobDetail, jsonResponse } from './test/fakeApi'
import { renderApp } from './test/render'

const column = (name: string) => screen.getByRole('region', { name })

describe('board', () => {
  test('draws the columns, totals and cards the API sends', async () => {
    fakeApi({
      'GET /api/board': () =>
        jsonResponse(
          board({
            found: [card({ verdict: 'go_caveats', caveat: 'Pede diploma em TI' })],
            applied: [card({ id: 2, title: 'Payroll Specialist', days_since_applied: 3 })],
          }),
        ),
      'GET /api/sources': () => jsonResponse(SOURCES),
    })
    renderApp()

    const found = await screen.findByRole('region', { name: 'Vagas encontradas' })
    expect(within(found).getByText('Treasury Analyst')).toBeInTheDocument()
    expect(within(found).getByText(/Pede diploma em TI/)).toBeInTheDocument()
    expect(within(column('Aplicações')).getByText('aplicada há 3 dias')).toBeInTheDocument()
    expect(within(column('Entrevista')).getByText('Nenhuma entrevista marcada')).toBeInTheDocument()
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
