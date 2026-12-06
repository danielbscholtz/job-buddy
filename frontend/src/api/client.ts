export type FieldError = { field: string | null; message: string }

/** Every API error has the same shape: {"detail": [{"field", "message"}]}. */
export class ApiError extends Error {
  readonly status: number
  readonly errors: FieldError[]

  constructor(status: number, errors: FieldError[]) {
    super(errors[0]?.message ?? `A API respondeu ${status}`)
    this.status = status
    this.errors = errors
  }

  /** Messages keyed by field, to show next to each input. */
  byField(): Record<string, string> {
    const result: Record<string, string> = {}
    for (const error of this.errors) {
      if (error.field && !result[error.field]) result[error.field] = error.message
    }
    return result
  }

  /** Messages that belong to no field (shown at the top of a form). */
  general(): string[] {
    return this.errors.filter((e) => !e.field).map((e) => e.message)
  }
}

function toFieldErrors(status: number, body: unknown): FieldError[] {
  const detail = (body as { detail?: unknown } | null)?.detail
  if (Array.isArray(detail)) return detail as FieldError[]
  return [{ field: null, message: `A API respondeu ${status}` }]
}

export async function request<T>(path: string, init: RequestInit = {}): Promise<T> {
  let response: Response
  try {
    response = await fetch(path, {
      ...init,
      headers: init.body ? { 'Content-Type': 'application/json', ...init.headers } : init.headers,
    })
  } catch {
    throw new ApiError(0, [{ field: null, message: 'Sem conexão com o backend' }])
  }

  if (response.status === 204) return undefined as T

  const body: unknown = await response.json().catch(() => null)
  if (!response.ok) throw new ApiError(response.status, toFieldErrors(response.status, body))
  return body as T
}

export const json = (data: unknown): RequestInit => ({ body: JSON.stringify(data) })
