import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { api } from '../../api/jobs'
import type { UpdateCategory } from '../../api/types'

/** The pending count for the desktop icon and the menu; refreshed every minute. */
export function usePendingUpdates() {
  return useQuery({
    queryKey: ['updates-count'],
    queryFn: api.updatesCount,
    refetchInterval: 60_000,
    select: (data) => data.pending,
  })
}

/** Accept, dismiss and edit: each refreshes the list, the counter and the board. */
export function useUpdateActions(onError: (message: string) => void) {
  const client = useQueryClient()
  const refresh = () => {
    client.invalidateQueries({ queryKey: ['updates'] })
    client.invalidateQueries({ queryKey: ['updates-count'] })
    client.invalidateQueries({ queryKey: ['board'] })
  }
  const fail = (what: string) => (error: Error) => onError(`Não deu para ${what}: ${error.message}`)
  return {
    accept: useMutation({
      mutationFn: api.acceptUpdate,
      onSuccess: refresh,
      onError: fail('aceitar'),
    }),
    dismiss: useMutation({
      mutationFn: api.dismissUpdate,
      onSuccess: refresh,
      onError: fail('descartar'),
    }),
    edit: useMutation({
      mutationFn: ({ id, ...change }: { id: number; job_id?: number; category?: UpdateCategory }) =>
        api.editUpdate(id, change),
      onSuccess: refresh,
      onError: fail('salvar a mudança'),
    }),
  }
}
