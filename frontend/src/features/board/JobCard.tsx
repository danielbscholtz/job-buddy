import { useDraggable } from '@dnd-kit/core'
import { CSS } from '@dnd-kit/utilities'
import * as Menu from '@radix-ui/react-dropdown-menu'
import { MoreHorizontal } from 'lucide-react'
import type { KeyboardEvent } from 'react'
import type { BoardCard, BoardColumn, ColumnKey } from '../../api/types'
import { FavoriteStar } from '../../components/FavoriteStar'
import { daysLabel, shortDate, VERDICT_LABEL } from '../../labels'
import styles from './JobCard.module.css'

type Props = {
  card: BoardCard
  column: ColumnKey
  columns: BoardColumn[]
  sourceLabel: string
  draggable: boolean
  onOpen: (id: number) => void
  onMove: (card: BoardCard, from: ColumnKey, to: ColumnKey) => void
  onToggleFavorite: (card: BoardCard) => void
}

function dateLine(card: BoardCard, column: ColumnKey): string {
  if (column === 'found' || card.days_since_applied === null) {
    return `publicada ${shortDate(card.published_at)}`
  }
  return `aplicada ${daysLabel(card.days_since_applied)}`
}

type BodyProps = {
  card: BoardCard
  column: ColumnKey
  columns: BoardColumn[]
  sourceLabel: string
  onMove: (card: BoardCard, from: ColumnKey, to: ColumnKey) => void
  onToggleFavorite: (card: BoardCard) => void
}

function CardBody({ card, column, columns, sourceLabel, onMove, onToggleFavorite }: BodyProps) {
  const showVerdict = column === 'found'
  return (
    <>
      <div className={styles.top}>
        <h4 className={styles.title}>{card.title}</h4>
        <FavoriteStar active={card.is_favorite} onToggle={() => onToggleFavorite(card)} />
      </div>
      <p className={styles.company}>{card.company}</p>

      {showVerdict && (
        <p className={`${styles.verdict} ${styles[card.verdict]}`}>
          {VERDICT_LABEL[card.verdict]}
          {card.match !== null && (
            <span
              className={styles.match}
              title={`${card.match}% dos requisitos obrigatórios atendidos (análise do Claude)`}
            >
              {card.match}%<span className="visually-hidden"> dos requisitos atendidos</span>
            </span>
          )}
          {card.caveat && <span className={styles.caveat}> · {card.caveat}</span>}
        </p>
      )}

      <div className={styles.meta}>
        <span className={styles.source}>{sourceLabel}</span>
        <span>{dateLine(card, column)}</span>
        {card.has_pending_update && (
          <span className={styles.pending} title="Resposta da empresa para revisar">
            <span className="visually-hidden">Resposta pendente</span>
          </span>
        )}
        <Menu.Root>
          <Menu.Trigger
            className={styles.moreButton}
            aria-label={`Mover ${card.title} para`}
            onClick={(event) => event.stopPropagation()}
            onPointerDown={(event) => event.stopPropagation()}
            onKeyDown={(event) => event.stopPropagation()}
          >
            <MoreHorizontal size={16} />
          </Menu.Trigger>
          <Menu.Portal>
            <Menu.Content
              className={styles.menu}
              align="end"
              sideOffset={4}
              onClick={(event) => event.stopPropagation()}
            >
              <Menu.Label className={styles.menuLabel}>Mover para</Menu.Label>
              {columns
                .filter((c) => c.key !== column)
                .map((target) => (
                  <Menu.Item
                    key={target.key}
                    className={styles.menuItem}
                    onSelect={() => onMove(card, column, target.key)}
                  >
                    {target.title}
                  </Menu.Item>
                ))}
            </Menu.Content>
          </Menu.Portal>
        </Menu.Root>
      </div>
    </>
  )
}

export function JobCard({
  card,
  column,
  columns,
  sourceLabel,
  draggable,
  onOpen,
  onMove,
  onToggleFavorite,
}: Props) {
  const { attributes, listeners, setNodeRef, transform, isDragging } = useDraggable({
    id: card.id,
    data: { card, column },
    disabled: !draggable,
  })

  const handleKeyDown = (event: KeyboardEvent<HTMLElement>) => {
    listeners?.onKeyDown?.(event)
    if (event.key === 'Enter' && !event.defaultPrevented) {
      event.preventDefault()
      onOpen(card.id)
    }
  }

  return (
    <article
      ref={setNodeRef}
      className={[styles.card, isDragging && styles.dragging].filter(Boolean).join(' ')}
      style={{ transform: isDragging ? undefined : CSS.Translate.toString(transform) }}
      {...attributes}
      {...listeners}
      aria-roledescription={draggable ? 'cartão arrastável' : 'cartão'}
      aria-label={`${card.title}, ${card.company}`}
      onKeyDown={handleKeyDown}
      onClick={() => onOpen(card.id)}
    >
      <CardBody
        card={card}
        column={column}
        columns={columns}
        sourceLabel={sourceLabel}
        onMove={onMove}
        onToggleFavorite={onToggleFavorite}
      />
    </article>
  )
}

/** Floating copy rendered in the DragOverlay, free of the column's scroll clipping. */
export function JobCardPreview({ card, column, columns, sourceLabel }: BodyProps) {
  return (
    <article className={`${styles.card} ${styles.overlay}`} style={{ pointerEvents: 'none' }}>
      <CardBody
        card={card}
        column={column}
        columns={columns}
        sourceLabel={sourceLabel}
        onMove={() => {}}
        onToggleFavorite={() => {}}
      />
    </article>
  )
}
