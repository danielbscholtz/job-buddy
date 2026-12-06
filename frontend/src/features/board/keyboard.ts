import type {
  Announcements,
  KeyboardCoordinateGetter,
  ScreenReaderInstructions,
} from '@dnd-kit/core'
import type { BoardColumn } from '../../api/types'

/** Arrow left/right jumps the picked card to the next column instead of moving it 25px. */
export const columnCoordinates: KeyboardCoordinateGetter = (event, { context }) => {
  const { collisionRect, droppableRects, droppableContainers } = context
  if (!collisionRect) return undefined
  if (event.code !== 'ArrowLeft' && event.code !== 'ArrowRight') return undefined
  event.preventDefault()

  const columns = droppableContainers
    .getEnabled()
    .map((container) => droppableRects.get(container.id))
    .filter((rect): rect is NonNullable<typeof rect> => Boolean(rect))
    .sort((a, b) => a.left - b.left)
  if (columns.length === 0) return undefined

  const centerX = collisionRect.left + collisionRect.width / 2
  const current = columns.findIndex((rect) => centerX >= rect.left && centerX <= rect.right)
  const step = event.code === 'ArrowRight' ? 1 : -1
  const next = columns[Math.min(Math.max(current + step, 0), columns.length - 1)]

  return { x: next.left + 12, y: next.top + 48 }
}

export const instructions: ScreenReaderInstructions = {
  draggable:
    'Para mover a vaga, aperte espaço, use as setas esquerda e direita para escolher a coluna e aperte espaço de novo. Esc cancela.',
}

export function announcements(columns: BoardColumn[]): Announcements {
  const title = (id: unknown) => columns.find((c) => c.key === id)?.title ?? 'fora do quadro'
  const label = (active: { data: { current?: Record<string, unknown> } }) => {
    const card = active.data.current?.card as { title?: string } | undefined
    return card?.title ?? 'Vaga'
  }
  return {
    onDragStart: ({ active }) => `${label(active)} pega.`,
    onDragOver: ({ active, over }) => `${label(active)} sobre ${title(over?.id)}.`,
    onDragEnd: ({ active, over }) =>
      over
        ? `${label(active)} solta em ${title(over.id)}.`
        : `${label(active)} solta fora do quadro.`,
    onDragCancel: ({ active }) => `Movimento de ${label(active)} cancelado.`,
  }
}
