import { useQuery } from '@tanstack/react-query'
import { fetchHealth } from './api/health'

function App() {
  const health = useQuery({ queryKey: ['health'], queryFn: fetchHealth })

  return (
    <main className="app">
      <h1>Job Buddy</h1>
      <p role="status">
        {health.isPending && 'Conectando ao backend…'}
        {health.isError && 'Backend fora do ar. Rode o uvicorn em backend/.'}
        {health.isSuccess && `Backend no ar · versão ${health.data.version}`}
      </p>
    </main>
  )
}

export default App
