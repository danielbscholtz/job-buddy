import { useEffect, useState } from 'react'

const format = new Intl.DateTimeFormat('pt-BR', { hour: '2-digit', minute: '2-digit' })

export function useClock(): string {
  const [now, setNow] = useState(() => new Date())
  useEffect(() => {
    const timer = window.setInterval(() => setNow(new Date()), 15_000)
    return () => window.clearInterval(timer)
  }, [])
  return format.format(now)
}
