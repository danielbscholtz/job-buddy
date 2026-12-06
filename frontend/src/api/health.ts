export type Health = {
  status: string
  version: string
}

export async function fetchHealth(): Promise<Health> {
  const response = await fetch('/api/health')
  if (!response.ok) {
    throw new Error(`API respondeu ${response.status}`)
  }
  return response.json()
}
