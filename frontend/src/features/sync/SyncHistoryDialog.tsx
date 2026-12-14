import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { History } from 'lucide-react'
import { useEffect, useRef } from 'react'
import type { AiStatus } from '../../api/types'
import { api } from '../../api/jobs'
import { Button3D } from '../../components/Button3D'
import { DialogWindow } from '../../components/DialogWindow'
import { EmptyState } from '../../components/EmptyState'
import { RUN_LABEL } from '../../labels'
import styles from './SyncHistoryDialog.module.css'

type Props = {
  open: boolean
  onOpenChange: (open: boolean) => void
  onMessage: (message: string, isError: boolean) => void
}

const when = new Intl.DateTimeFormat('pt-BR', {
  day: '2-digit',
  month: 'short',
  hour: '2-digit',
  minute: '2-digit',
})

/** The last runs of each source, with counts and errors, plus "Refazer triagem". */
export function SyncHistoryDialog({ open, onOpenChange, onMessage }: Props) {
  const client = useQueryClient()
  const runs = useQuery({ queryKey: ['sync-runs'], queryFn: api.syncRuns, enabled: open })
  const sources = useQuery({ queryKey: ['sources'], queryFn: api.sources, staleTime: Infinity })
  const label = (key: string) =>
    sources.data?.find((s) => s.key === key)?.label ?? RUN_LABEL[key] ?? key
  const rerun = useMutation({
    mutationFn: api.rerunTriage,
    onSuccess: ({ jobs_triaged }) =>
      onMessage(
        `Triagem refeita em ${jobs_triaged} ${jobs_triaged === 1 ? 'vaga' : 'vagas'}`,
        false,
      ),
    onError: (error) => onMessage(`Não deu para refazer a triagem: ${error.message}`, true),
    onSettled: () => client.invalidateQueries({ queryKey: ['board'] }),
  })

  const ai = useQuery({
    queryKey: ['ai-status'],
    queryFn: api.aiStatus,
    enabled: open,
    refetchInterval: (query) => (query.state.data?.running ? 2000 : false),
  })
  const startAi = useMutation({
    mutationFn: api.startAi,
    onSuccess: (status) => client.setQueryData(['ai-status'], status),
    onError: (error) => onMessage(`Não deu para iniciar a análise: ${error.message}`, true),
  })
  // When a run ends, the verdicts changed: refresh the board once.
  const wasRunning = useRef(false)
  useEffect(() => {
    const running = ai.data?.running ?? false
    if (wasRunning.current && !running) client.invalidateQueries({ queryKey: ['board'] })
    wasRunning.current = running
  }, [ai.data?.running, client])

  const footer = (
    <div className={styles.footer}>
      <Button3D variant="secondary" disabled={rerun.isPending} onClick={() => rerun.mutate()}>
        Refazer triagem
      </Button3D>
    </div>
  )

  return (
    <DialogWindow open={open} onOpenChange={onOpenChange} title="Coletas" footer={footer}>
      <div className={styles.body}>
        {ai.data && (
          <AiPanel status={ai.data} starting={startAi.isPending} onStart={() => startAi.mutate()} />
        )}
        {runs.isPending && <p className={styles.muted}>Carregando…</p>}
        {runs.isError && <p role="alert">Não deu para carregar: {runs.error.message}</p>}
        {runs.data?.length === 0 && (
          <EmptyState icon={<History size={28} />}>
            Nenhuma coleta ainda. Use “Buscar agora” na barra do topo.
          </EmptyState>
        )}
        {runs.data && runs.data.length > 0 && (
          <table className={styles.table}>
            <thead>
              <tr>
                <th scope="col">Quando</th>
                <th scope="col">Fonte</th>
                <th scope="col">Lidos</th>
                <th scope="col">Novas</th>
                <th scope="col">Puladas</th>
                <th scope="col">Resultado</th>
              </tr>
            </thead>
            <tbody>
              {runs.data.map((run) => (
                <tr key={run.id}>
                  <td>{when.format(new Date(run.started_at))}</td>
                  <td>{label(run.source)}</td>
                  <td>{run.items_read}</td>
                  <td>{run.jobs_created}</td>
                  <td>{run.jobs_skipped}</td>
                  <td className={run.error ? styles.error : undefined}>
                    {run.error ? `Erro: ${run.error}` : run.finished_at ? 'OK' : 'Em andamento'}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </div>
    </DialogWindow>
  )
}

function AiPanel({
  status,
  starting,
  onStart,
}: {
  status: AiStatus
  starting: boolean
  onStart: () => void
}) {
  if (!status.enabled) {
    return (
      <p className={styles.aiPanel}>
        Análise com Claude desligada. Para ligar, defina AI_TRIAGE_ENABLED=true no backend/.env (API
        paga, cobrada à parte do plano do Claude).
      </p>
    )
  }
  return (
    <div className={styles.aiPanel} aria-live="polite">
      <p>
        <strong>Análise com Claude</strong> ({status.model}):{' '}
        {status.running
          ? `analisando… ${status.analyzed} prontas, ${status.pending} na fila`
          : `${status.pending} ${status.pending === 1 ? 'vaga aguardando' : 'vagas aguardando'}`}
        {!status.running && (status.analyzed > 0 || status.failed > 0) && (
          <>
            {' '}
            · última rodada: {status.analyzed} analisadas, {status.failed} com erro
          </>
        )}
      </p>
      {status.last_error && <p className={styles.error}>{status.last_error}</p>}
      {!status.running && status.pending > 0 && (
        <Button3D variant="secondary" disabled={starting} onClick={onStart}>
          Analisar agora
        </Button3D>
      )}
    </div>
  )
}
