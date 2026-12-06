import { useMutation, useQueryClient } from '@tanstack/react-query'
import { useState, type FormEvent } from 'react'
import { ApiError } from '../../api/client'
import { api } from '../../api/jobs'
import type { JobCreate, WorkMode } from '../../api/types'
import { Button3D } from '../../components/Button3D'
import { DialogWindow } from '../../components/DialogWindow'
import { Field, inputClass } from '../../components/Field'
import { WORK_MODE_LABEL } from '../../labels'
import styles from './NewJobDialog.module.css'

type Props = {
  open: boolean
  onOpenChange: (open: boolean) => void
  onCreated: (id: number) => void
}

const EMPTY: JobCreate = { title: '', company: '', url: '', location: '', work_mode: 'unknown' }

/** The form validates nothing: the API checks every field and its messages show here. */
export function NewJobDialog({ open, onOpenChange, onCreated }: Props) {
  const client = useQueryClient()
  const [form, setForm] = useState<JobCreate>(EMPTY)
  const create = useMutation({
    mutationFn: api.createJob,
    onSuccess: (job) => {
      client.invalidateQueries({ queryKey: ['board'] })
      setForm(EMPTY)
      onOpenChange(false)
      onCreated(job.id)
    },
  })

  const errors = create.error instanceof ApiError ? create.error.byField() : {}
  const general =
    create.error instanceof ApiError
      ? create.error.general()
      : create.error
        ? [create.error.message]
        : []

  const set = (field: keyof JobCreate) => (value: string) =>
    setForm((current) => ({ ...current, [field]: value }))

  const submit = (event: FormEvent) => {
    event.preventDefault()
    create.mutate(form)
  }

  const close = (next: boolean) => {
    if (!next) create.reset()
    onOpenChange(next)
  }

  return (
    <DialogWindow
      open={open}
      onOpenChange={close}
      title="Nova vaga"
      size="small"
      footer={
        <>
          <Button3D variant="secondary" onClick={() => close(false)}>
            Cancelar
          </Button3D>
          <Button3D type="submit" form="new-job" disabled={create.isPending}>
            {create.isPending ? 'Salvando…' : 'Salvar'}
          </Button3D>
        </>
      }
    >
      <form id="new-job" className={styles.form} noValidate onSubmit={submit}>
        {general.map((message) => (
          <p key={message} className={styles.general} role="alert">
            {message}
          </p>
        ))}
        <Field label="Cargo" error={errors.title}>
          {(props) => (
            <input
              {...props}
              className={inputClass}
              value={form.title}
              onChange={(e) => set('title')(e.target.value)}
              autoFocus
            />
          )}
        </Field>
        <Field label="Empresa" error={errors.company}>
          {(props) => (
            <input
              {...props}
              className={inputClass}
              value={form.company}
              onChange={(e) => set('company')(e.target.value)}
            />
          )}
        </Field>
        <Field label="Link do anúncio" error={errors.url}>
          {(props) => (
            <input
              {...props}
              className={inputClass}
              type="text"
              inputMode="url"
              placeholder="https://"
              value={form.url}
              onChange={(e) => set('url')(e.target.value)}
            />
          )}
        </Field>
        <div className={styles.row}>
          <Field label="Local" error={errors.location}>
            {(props) => (
              <input
                {...props}
                className={inputClass}
                placeholder="Ex.: Remoto, Brasil"
                value={form.location}
                onChange={(e) => set('location')(e.target.value)}
              />
            )}
          </Field>
          <Field label="Modalidade" error={errors.work_mode}>
            {(props) => (
              <select
                {...props}
                className={inputClass}
                value={form.work_mode}
                onChange={(e) => set('work_mode')(e.target.value as WorkMode)}
              >
                {Object.entries(WORK_MODE_LABEL).map(([value, label]) => (
                  <option key={value} value={value}>
                    {label}
                  </option>
                ))}
              </select>
            )}
          </Field>
        </div>
      </form>
    </DialogWindow>
  )
}
