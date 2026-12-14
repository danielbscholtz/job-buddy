import type { SyncRun } from '../../api/types'

// Replies from companies run with the sources but bring no jobs.
const REPLIES = 'gmail_updates'

const plural = (n: number, one: string, many: string) => `${n} ${n === 1 ? one : many}`

/** "12 itens lidos, 3 vagas novas" for one run or the sum of several. */
export function syncSummary(runs: SyncRun[]): string {
  const jobRuns = runs.filter((run) => run.source !== REPLIES)
  const read = jobRuns.reduce((sum, run) => sum + run.items_read, 0)
  const created = jobRuns.reduce((sum, run) => sum + run.jobs_created, 0)
  const replies = runs.filter((run) => run.source === REPLIES && !run.error)
  const answered = replies.reduce((sum, run) => sum + run.jobs_created, 0)
  const failed = runs.filter((run) => run.error).length
  let text = `${plural(read, 'item lido', 'itens lidos')}, ${plural(created, 'vaga nova', 'vagas novas')}`
  if (answered > 0) text += `, ${plural(answered, 'resposta nova', 'respostas novas')}`
  return failed
    ? `${text}. ${plural(failed, 'fonte falhou', 'fontes falharam')}: veja Coletas.`
    : text
}
