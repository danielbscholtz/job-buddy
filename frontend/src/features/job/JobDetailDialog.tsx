import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import {
  Building2,
  CalendarDays,
  ExternalLink,
  Globe2,
  MapPin,
  Trash2,
  Wallet,
  type LucideIcon,
} from 'lucide-react'
import { useState, type FormEvent, type ReactNode } from 'react'
import { ApiError } from '../../api/client'
import { api } from '../../api/jobs'
import type { JobDetail, JobStatus, Verdict } from '../../api/types'
import { Button3D } from '../../components/Button3D'
import { DialogWindow } from '../../components/DialogWindow'
import { FavoriteStar } from '../../components/FavoriteStar'
import { Field, inputClass } from '../../components/Field'
import { StatusBadge } from '../../components/StatusBadge'
import {
  PICKABLE_STATUSES,
  STATUS_LABEL,
  VERDICT_LABEL,
  WORK_MODE_LABEL,
  shortDate,
} from '../../labels'
import { AiAnalysis } from './AiAnalysis'
import styles from './JobDetailDialog.module.css'

const VERDICTS: Verdict[] = ['go', 'go_caveats', 'no_go', 'review']

type Props = {
  jobId: number | null
  onClose: () => void
  onError: (message: string) => void
}

function Section({ title, children }: { title: string; children: ReactNode }) {
  const [open, setOpen] = useState(true)
  return (
    <section className={styles.section}>
      <h3 className={styles.sectionTitle}>
        <button type="button" aria-expanded={open} onClick={() => setOpen((o) => !o)}>
          <span aria-hidden>{open ? '—' : '+'}</span>
          {title}
        </button>
      </h3>
      {open && <div className={styles.sectionBody}>{children}</div>}
    </section>
  )
}

function Meta({ icon: Icon, label, value }: { icon: LucideIcon; label: string; value: string }) {
  return (
    <div className={styles.meta}>
      <Icon size={16} aria-hidden />
      <dt>{label}</dt>
      <dd>{value}</dd>
    </div>
  )
}

function useJobActions(job: JobDetail | undefined, onError: (m: string) => void) {
  const client = useQueryClient()
  const refresh = () => {
    client.invalidateQueries({ queryKey: ['board'] })
    if (job) client.invalidateQueries({ queryKey: ['job', job.id] })
  }
  const fail = (prefix: string) => (error: Error) => onError(`${prefix}: ${error.message}`)

  return {
    status: useMutation({
      mutationFn: (status: JobStatus) => api.setStatus(job!.id, status),
      onSuccess: (updated) => client.setQueryData(['job', updated.id], updated),
      onError: fail('Não deu para mudar o status'),
      onSettled: refresh,
    }),
    verdict: useMutation({
      mutationFn: (verdict: Verdict | null) => api.setVerdictOverride(job!.id, verdict),
      onSuccess: (updated) => client.setQueryData(['job', updated.id], updated),
      onError: fail('Não deu para mudar o veredito'),
      onSettled: refresh,
    }),
    favorite: useMutation({
      mutationFn: (value: boolean) => api.setFavorite(job!.id, value),
      onError: fail('Não deu para atualizar a favorita'),
      onSettled: refresh,
    }),
    addNote: useMutation({
      mutationFn: (body: string) => api.addNote(job!.id, body),
      onSettled: refresh,
    }),
    deleteNote: useMutation({
      mutationFn: api.deleteNote,
      onError: fail('Não deu para excluir a nota'),
      onSettled: refresh,
    }),
    deleteJob: useMutation({
      mutationFn: () => api.deleteJob(job!.id),
      onError: fail('Não deu para excluir a vaga'),
      onSuccess: () => client.invalidateQueries({ queryKey: ['board'] }),
    }),
  }
}

export function JobDetailDialog({ jobId, onClose, onError }: Props) {
  const job = useQuery({
    queryKey: ['job', jobId],
    queryFn: () => api.job(jobId!),
    enabled: jobId !== null,
  })
  const data = job.data
  const sources = useQuery({ queryKey: ['sources'], queryFn: api.sources, staleTime: Infinity })
  const sourceLabel = (key: string) => sources.data?.find((s) => s.key === key)?.label ?? key
  const actions = useJobActions(data, onError)
  const [note, setNote] = useState('')
  const [confirmDelete, setConfirmDelete] = useState(false)

  const noteError =
    actions.addNote.error instanceof ApiError
      ? (actions.addNote.error.byField().body ?? actions.addNote.error.message)
      : actions.addNote.error?.message

  const submitNote = (event: FormEvent) => {
    event.preventDefault()
    actions.addNote.mutate(note, { onSuccess: () => setNote('') })
  }

  const close = (open: boolean) => {
    if (open) return
    setConfirmDelete(false)
    setNote('')
    actions.addNote.reset()
    onClose()
  }

  const footer = data && (
    <div className={styles.footer}>
      {confirmDelete ? (
        <>
          <span className={styles.confirm}>Excluir esta vaga e as notas de vez?</span>
          <Button3D variant="secondary" onClick={() => setConfirmDelete(false)}>
            Cancelar
          </Button3D>
          <Button3D
            disabled={actions.deleteJob.isPending}
            onClick={() => actions.deleteJob.mutate(undefined, { onSuccess: () => close(false) })}
          >
            Excluir de vez
          </Button3D>
        </>
      ) : (
        <Button3D
          variant="secondary"
          icon={<Trash2 size={16} />}
          onClick={() => setConfirmDelete(true)}
        >
          Excluir vaga
        </Button3D>
      )}
    </div>
  )

  return (
    <DialogWindow
      open={jobId !== null}
      onOpenChange={close}
      title={data ? data.title : 'Detalhe da vaga'}
      footer={footer}
    >
      {job.isPending && <p className={styles.loading}>Carregando…</p>}
      {job.isError && (
        <p className={styles.loading} role="alert">
          Não deu para abrir a vaga: {job.error.message}
        </p>
      )}
      {data && (
        <div className={styles.detail}>
          <header className={styles.head}>
            <div className={styles.headText}>
              <p className={styles.kicker}>
                <StatusBadge status={data.status} />
                <span>{VERDICT_LABEL[data.verdict_override ?? data.verdict]}</span>
              </p>
              <h2 className={styles.title}>{data.title}</h2>
              <p className={styles.subtitle}>{data.company}</p>
            </div>
            <FavoriteStar
              active={data.is_favorite}
              disabled={actions.favorite.isPending}
              onToggle={() => actions.favorite.mutate(!data.is_favorite)}
            />
          </header>

          <div className={styles.actions}>
            <Field label="Status">
              {(props) => (
                <select
                  {...props}
                  className={inputClass}
                  value={data.status}
                  disabled={actions.status.isPending || data.status === 'discarded'}
                  onChange={(e) => actions.status.mutate(e.target.value as JobStatus)}
                >
                  {PICKABLE_STATUSES.map((status) => (
                    <option key={status} value={status}>
                      {STATUS_LABEL[status]}
                    </option>
                  ))}
                </select>
              )}
            </Field>
            <Field label="Veredito">
              {(props) => (
                <select
                  {...props}
                  className={inputClass}
                  value={data.verdict_override ?? ''}
                  disabled={actions.verdict.isPending}
                  onChange={(e) =>
                    actions.verdict.mutate((e.target.value || null) as Verdict | null)
                  }
                >
                  <option value="">Automático ({VERDICT_LABEL[data.verdict]})</option>
                  {VERDICTS.map((verdict) => (
                    <option key={verdict} value={verdict}>
                      {VERDICT_LABEL[verdict]}
                    </option>
                  ))}
                </select>
              )}
            </Field>
            <a className={styles.link} href={data.url} target="_blank" rel="noreferrer">
              Abrir anúncio <ExternalLink size={14} aria-hidden />
            </a>
          </div>

          <dl className={styles.metaGrid}>
            <Meta icon={MapPin} label="Local" value={data.location || 'Não informado'} />
            <Meta icon={Building2} label="Modalidade" value={WORK_MODE_LABEL[data.work_mode]} />
            <Meta icon={Wallet} label="Salário" value={data.salary_text ?? 'Não informado'} />
            <Meta icon={Globe2} label="Fonte" value={sourceLabel(data.source)} />
            <Meta icon={CalendarDays} label="Publicada" value={shortDate(data.published_at)} />
            {data.applied_at && (
              <Meta icon={CalendarDays} label="Aplicada" value={shortDate(data.applied_at)} />
            )}
          </dl>

          {data.source === 'himalayas' && (
            <p className={styles.credit}>
              Vaga via{' '}
              <a href="https://himalayas.app" target="_blank" rel="noreferrer">
                Himalayas
              </a>
            </p>
          )}

          {data.verdict_reasons.length > 0 && (
            <Section title="Triagem">
              <ul className={styles.reasons}>
                {data.verdict_reasons.map((reason) => (
                  <li key={reason}>{reason}</li>
                ))}
              </ul>
            </Section>
          )}

          {data.source !== 'manual' && (
            <Section title="Análise do Claude">
              <AiAnalysis job={data} />
            </Section>
          )}

          {data.description && (
            <Section title="Descrição">
              <p className={styles.description}>{data.description}</p>
            </Section>
          )}

          <Section title={`Notas (${data.notes.length})`}>
            {data.notes.length > 0 && (
              <ol className={styles.notes}>
                {data.notes.map((n) => (
                  <li key={n.id}>
                    <div>
                      <time className={styles.noteDate}>{shortDate(n.created_at)}</time>
                      <p>{n.body}</p>
                    </div>
                    <button
                      type="button"
                      className={styles.noteDelete}
                      aria-label="Excluir nota"
                      onClick={() => actions.deleteNote.mutate(n.id)}
                    >
                      <Trash2 size={15} />
                    </button>
                  </li>
                ))}
              </ol>
            )}
            <form className={styles.noteForm} noValidate onSubmit={submitNote}>
              <Field label="Nova nota" error={noteError}>
                {(props) => (
                  <textarea
                    {...props}
                    className={inputClass}
                    rows={3}
                    value={note}
                    onChange={(e) => setNote(e.target.value)}
                  />
                )}
              </Field>
              <Button3D type="submit" variant="secondary" disabled={actions.addNote.isPending}>
                Adicionar nota
              </Button3D>
            </form>
          </Section>
        </div>
      )}
    </DialogWindow>
  )
}
