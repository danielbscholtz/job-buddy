import { useQuery } from '@tanstack/react-query'
import { ExternalLink, MailCheck } from 'lucide-react'
import { useState } from 'react'
import { api } from '../../api/jobs'
import type { Update, UpdateCategory } from '../../api/types'
import { Button3D } from '../../components/Button3D'
import { DialogWindow } from '../../components/DialogWindow'
import { EmptyState } from '../../components/EmptyState'
import { inputClass } from '../../components/Field'
import { StatusBadge } from '../../components/StatusBadge'
import { CATEGORY_LABEL, STATUS_LABEL, shortDate } from '../../labels'
import { useUpdateActions } from './useUpdates'
import styles from './UpdatesDialog.module.css'

type Props = {
  open: boolean
  onOpenChange: (open: boolean) => void
  onOpenJob: (id: number) => void
  onError: (message: string) => void
}

const CATEGORIES = Object.keys(CATEGORY_LABEL) as UpdateCategory[]

/** Replies from companies: the app suggests, the person decides. Nothing moves alone. */
export function UpdatesDialog({ open, onOpenChange, onOpenJob, onError }: Props) {
  const updates = useQuery({ queryKey: ['updates'], queryFn: api.updates, enabled: open })
  const actions = useUpdateActions(onError)

  return (
    <DialogWindow open={open} onOpenChange={onOpenChange} title="Atualizações">
      <div className={styles.body}>
        <p className={styles.intro}>
          Respostas das empresas lidas no Gmail. Aceitar muda o status da vaga e registra o e-mail
          numa nota; nada muda sem você aceitar.
        </p>
        {updates.isPending && <p className={styles.muted}>Carregando…</p>}
        {updates.isError && <p role="alert">Não deu para carregar: {updates.error.message}</p>}
        {updates.data?.length === 0 && (
          <EmptyState icon={<MailCheck size={28} />}>
            Nenhuma resposta para revisar. Elas chegam a cada busca.
          </EmptyState>
        )}
        <ul className={styles.list}>
          {updates.data?.map((update) => (
            <UpdateItem
              key={update.id}
              update={update}
              busy={actions.accept.isPending || actions.dismiss.isPending || actions.edit.isPending}
              onAccept={() => actions.accept.mutate(update.id)}
              onDismiss={() => actions.dismiss.mutate(update.id)}
              onCategory={(category) => actions.edit.mutate({ id: update.id, category })}
              onLink={(job_id) => actions.edit.mutate({ id: update.id, job_id })}
              onOpenJob={onOpenJob}
            />
          ))}
        </ul>
      </div>
    </DialogWindow>
  )
}

type ItemProps = {
  update: Update
  busy: boolean
  onAccept: () => void
  onDismiss: () => void
  onCategory: (category: UpdateCategory) => void
  onLink: (jobId: number) => void
  onOpenJob: (id: number) => void
}

function UpdateItem({
  update,
  busy,
  onAccept,
  onDismiss,
  onCategory,
  onLink,
  onOpenJob,
}: ItemProps) {
  const [linking, setLinking] = useState(update.job === null)
  const action = update.suggested_status
    ? `Mover para ${STATUS_LABEL[update.suggested_status]}`
    : 'Só registrar a nota'
  return (
    <li className={styles.item} aria-label={update.subject}>
      <header className={styles.head}>
        <span className={`${styles.category} ${styles[update.category]}`}>
          {CATEGORY_LABEL[update.category]}
        </span>
        <h3 className={styles.subject}>{update.subject}</h3>
        <time className={styles.date} dateTime={update.received_at}>
          {shortDate(update.received_at)}
        </time>
      </header>
      <p className={styles.sender}>{update.sender}</p>
      <p className={styles.snippet}>{update.snippet}</p>

      <div className={styles.job}>
        {update.job ? (
          <>
            <span>Vaga:</span>
            <button
              type="button"
              className={styles.jobLink}
              onClick={() => onOpenJob(update.job!.id)}
            >
              {update.job.title} · {update.job.company}
            </button>
            <StatusBadge status={update.job.status} />
            {!linking && (
              <button type="button" className={styles.textButton} onClick={() => setLinking(true)}>
                Trocar vaga
              </button>
            )}
          </>
        ) : (
          <span className={styles.warning}>Nenhuma vaga ligada a este e-mail.</span>
        )}
      </div>
      {linking && (
        <LinkPicker
          initial={senderName(update.sender)}
          disabled={busy}
          onLink={(id) => {
            onLink(id)
            setLinking(false)
          }}
          onCancel={update.job ? () => setLinking(false) : undefined}
        />
      )}

      <div className={styles.actions}>
        <label className={styles.inline}>
          <span>Categoria</span>
          <select
            className={inputClass}
            value={update.category}
            disabled={busy}
            onChange={(e) => onCategory(e.target.value as UpdateCategory)}
          >
            {CATEGORIES.map((category) => (
              <option key={category} value={category}>
                {CATEGORY_LABEL[category]}
              </option>
            ))}
          </select>
        </label>
        <a className={styles.mail} href={update.gmail_url} target="_blank" rel="noreferrer">
          Abrir no Gmail <ExternalLink size={14} aria-hidden />
        </a>
        <span className={styles.spacer} />
        <Button3D variant="secondary" disabled={busy} onClick={onDismiss}>
          Descartar
        </Button3D>
        <Button3D
          disabled={busy || update.job === null}
          title={update.job ? undefined : 'Ligue o e-mail a uma vaga primeiro'}
          onClick={onAccept}
        >
          Aceitar: {action}
        </Button3D>
      </div>
    </li>
  )
}

/** "Quality Digital <no-reply@gupy.com.br>" gives "Quality Digital", a first search. */
function senderName(sender: string): string {
  const name = sender
    .replace(/<[^>]*>/, '')
    .replace(/"/g, '')
    .trim()
  if (name.includes('@')) return '' // only an address, often the recruiting system's
  return /hiring team|talent|recruit/i.test(name) ? name.split(/\s+/)[0] : name
}

function LinkPicker({
  initial,
  disabled,
  onLink,
  onCancel,
}: {
  initial: string
  disabled: boolean
  onLink: (id: number) => void
  onCancel?: () => void
}) {
  const [q, setQ] = useState(initial)
  const [chosen, setChosen] = useState('')
  const search = q.trim()
  const jobs = useQuery({
    queryKey: ['jobs', search],
    queryFn: () => api.jobs({ q: search }),
    enabled: search.length >= 2,
  })
  const items = jobs.data?.items ?? []
  return (
    <div className={styles.picker}>
      <label className={styles.inline}>
        <span>Buscar vaga</span>
        <input
          className={inputClass}
          value={q}
          onChange={(e) => {
            setQ(e.target.value)
            setChosen('')
          }}
          placeholder="Empresa ou cargo"
        />
      </label>
      <label className={styles.inline}>
        <span>Vaga</span>
        <select
          className={inputClass}
          value={chosen}
          onChange={(e) => setChosen(e.target.value)}
          disabled={items.length === 0}
        >
          <option value="">
            {search.length < 2
              ? 'Digite para buscar'
              : jobs.isPending
                ? 'Buscando…'
                : `${items.length} ${items.length === 1 ? 'vaga' : 'vagas'}`}
          </option>
          {items.map((job) => (
            <option key={job.id} value={job.id}>
              {job.title} · {job.company} ({STATUS_LABEL[job.status]})
            </option>
          ))}
        </select>
      </label>
      <Button3D
        variant="secondary"
        disabled={disabled || !chosen}
        onClick={() => onLink(Number(chosen))}
      >
        Vincular
      </Button3D>
      {onCancel && (
        <button type="button" className={styles.textButton} onClick={onCancel}>
          Cancelar
        </button>
      )}
      {search.length >= 2 && jobs.isSuccess && items.length === 0 && (
        <p className={styles.hint}>
          Nenhuma vaga com esse nome. Cadastre em “Nova vaga” e volte aqui.
        </p>
      )}
    </div>
  )
}
