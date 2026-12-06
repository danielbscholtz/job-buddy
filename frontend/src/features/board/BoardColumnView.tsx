import { useDroppable } from '@dnd-kit/core'
import { Inbox } from 'lucide-react'
import type { BoardCard, BoardColumn, ColumnKey } from '../../api/types'
import { Button3D } from '../../components/Button3D'
import { EmptyState } from '../../components/EmptyState'
import { JobCard } from './JobCard'
import styles from './BoardColumnView.module.css'

type Props = {
  column: BoardColumn
  columns: BoardColumn[]
  sourceLabels: Record<string, string>
  draggable: boolean
  loadingMore: boolean
  hidden?: boolean
  onOpen: (id: number) => void
  onMove: (card: BoardCard, from: ColumnKey, to: ColumnKey) => void
  onToggleFavorite: (card: BoardCard) => void
  onLoadMore: (column: BoardColumn) => void
}

const EMPTY_TEXT: Record<ColumnKey, string> = {
  found: 'Nenhuma vaga nova por aqui',
  applied: 'Nenhuma candidatura esperando resposta',
  active: 'Nenhum processo em andamento',
  interview: 'Nenhuma entrevista marcada',
  rejected: 'Nenhuma recusa nos últimos 30 dias',
}

export function BoardColumnView({
  column,
  columns,
  sourceLabels,
  draggable,
  loadingMore,
  hidden,
  onOpen,
  onMove,
  onToggleFavorite,
  onLoadMore,
}: Props) {
  const { setNodeRef, isOver } = useDroppable({ id: column.key, data: { column } })
  const headingId = `column-${column.key}`

  return (
    <section
      ref={setNodeRef}
      id={`panel-${column.key}`}
      className={[styles.column, isOver && styles.over].filter(Boolean).join(' ')}
      aria-labelledby={headingId}
      role={hidden === undefined ? undefined : 'tabpanel'}
      hidden={hidden}
    >
      <header className={styles.header}>
        <h3 id={headingId} className={styles.title} tabIndex={-1}>
          {column.title}
        </h3>
        <span className={styles.count} aria-label={`${column.total} vagas`}>
          {column.total}
        </span>
      </header>
      <div className={styles.cards}>
        {column.cards.length === 0 ? (
          <EmptyState icon={<Inbox size={28} />}>{EMPTY_TEXT[column.key]}</EmptyState>
        ) : (
          column.cards.map((card) => (
            <JobCard
              key={card.id}
              card={card}
              column={column.key}
              columns={columns}
              sourceLabel={sourceLabels[card.source] ?? card.source}
              draggable={draggable}
              onOpen={onOpen}
              onMove={onMove}
              onToggleFavorite={onToggleFavorite}
            />
          ))
        )}
        {column.cards.length < column.total && (
          <Button3D
            variant="secondary"
            className={styles.more}
            disabled={loadingMore}
            onClick={() => onLoadMore(column)}
          >
            {loadingMore
              ? 'Carregando…'
              : `Carregar mais (${column.total - column.cards.length} restantes)`}
          </Button3D>
        )}
      </div>
    </section>
  )
}
