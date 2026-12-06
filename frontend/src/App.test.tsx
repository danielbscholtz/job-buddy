import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { render, screen } from '@testing-library/react'
import { afterEach, vi } from 'vitest'
import App from './App'

function renderApp() {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } })
  return render(
    <QueryClientProvider client={client}>
      <App />
    </QueryClientProvider>,
  )
}

afterEach(() => {
  vi.unstubAllGlobals()
})

test('shows the backend version when /api/health answers', async () => {
  vi.stubGlobal(
    'fetch',
    vi
      .fn()
      .mockResolvedValue(
        new Response(JSON.stringify({ status: 'ok', version: '0.1.0' }), { status: 200 }),
      ),
  )
  renderApp()
  expect(await screen.findByText('Backend no ar · versão 0.1.0')).toBeInTheDocument()
})

test('shows an error when the backend is down', async () => {
  vi.stubGlobal('fetch', vi.fn().mockResolvedValue(new Response('', { status: 503 })))
  renderApp()
  expect(await screen.findByText(/Backend fora do ar/)).toBeInTheDocument()
})
