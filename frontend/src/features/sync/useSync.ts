import { useMutation, useQueryClient } from '@tanstack/react-query'
import { api } from '../../api/jobs'
import { syncSummary } from './summary'

/** "Buscar agora": runs every active source, then refreshes the board and the history. */
export function useSync(onDone: (message: string, isError: boolean) => void) {
  const client = useQueryClient()
  return useMutation({
    mutationFn: api.sync,
    onSuccess: (runs) =>
      onDone(
        syncSummary(runs),
        runs.some((run) => run.error),
      ),
    onError: (error) => onDone(`Não deu para buscar vagas: ${error.message}`, true),
    onSettled: () => {
      client.invalidateQueries({ queryKey: ['board'] })
      client.invalidateQueries({ queryKey: ['sync-runs'] })
      client.invalidateQueries({ queryKey: ['updates'] })
      client.invalidateQueries({ queryKey: ['updates-count'] })
    },
  })
}
