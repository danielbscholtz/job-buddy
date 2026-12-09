import { Check, CircleDashed, X } from 'lucide-react'
import type { AiRequirement, JobDetail } from '../../api/types'
import { VERDICT_LABEL, shortDate } from '../../labels'
import styles from './AiAnalysis.module.css'

const STATUS = {
  met: { icon: Check, label: 'Atende', className: styles.met },
  partial: { icon: CircleDashed, label: 'Parcial', className: styles.partial },
  missing: { icon: X, label: 'Não atende', className: styles.missing },
}

const KIND_NOTE: Partial<Record<AiRequirement['kind'], string>> = {
  tool: 'ferramenta, não conta',
  education: 'formação, não conta',
  trait: 'comportamental, não conta',
}

/** Claude's requirement-by-requirement reading of the job against the profile. */
export function AiAnalysis({ job }: { job: JobDetail }) {
  if (!job.ai_checked_at) {
    return (
      <p className={styles.muted}>
        {job.ai_error ? `A análise falhou: ${job.ai_error}` : 'Ainda não analisada pelo Claude.'}
      </p>
    )
  }
  const requirements = job.ai_requirements ?? []
  const required = requirements.filter((r) => r.required)
  const optional = requirements.filter((r) => !r.required)
  return (
    <div className={styles.analysis}>
      <p className={styles.headline}>
        <strong>{job.ai_coverage}% dos requisitos</strong>
        {job.ai_verdict && <span> · {VERDICT_LABEL[job.ai_verdict]}</span>}
      </p>
      {job.ai_summary && <p>{job.ai_summary}</p>}
      <RequirementList title="Obrigatórios" items={required} />
      <RequirementList title="Desejáveis" items={optional} />
      <p className={styles.muted}>
        {job.ai_model} · {shortDate(job.ai_checked_at)}
      </p>
    </div>
  )
}

function RequirementList({ title, items }: { title: string; items: AiRequirement[] }) {
  if (items.length === 0) return null
  return (
    <>
      <h4 className={styles.listTitle}>{title}</h4>
      <ul className={styles.list}>
        {items.map((item, index) => {
          const status = STATUS[item.status]
          const Icon = status.icon
          return (
            <li key={`${item.text}-${index}`}>
              <Icon size={16} className={status.className} aria-label={status.label} />
              <div>
                <span>{item.text}</span>
                {KIND_NOTE[item.kind] && (
                  <span className={styles.note}> ({KIND_NOTE[item.kind]})</span>
                )}
                {item.evidence && <p className={styles.evidence}>{item.evidence}</p>}
              </div>
            </li>
          )
        })}
      </ul>
    </>
  )
}
