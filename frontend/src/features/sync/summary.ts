import type { SyncRun } from '../../api/types'

const plural = (n: number, one: string, many: string) => `${n} ${n === 1 ? one : many}`

/** "12 itens lidos, 3 vagas novas" for one run or the sum of several. */
export function syncSummary(runs: SyncRun[]): string {
  const read = runs.reduce((sum, run) => sum + run.items_read, 0)
  const created = runs.reduce((sum, run) => sum + run.jobs_created, 0)
  const failed = runs.filter((run) => run.error).length
  const text = `${plural(read, 'item lido', 'itens lidos')}, ${plural(created, 'vaga nova', 'vagas novas')}`
  return failed
    ? `${text}. ${plural(failed, 'fonte falhou', 'fontes falharam')}: veja Coletas.`
    : text
}
