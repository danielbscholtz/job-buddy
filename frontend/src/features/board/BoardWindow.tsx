import {
  DndContext,
  DragOverlay,
  KeyboardSensor,
  PointerSensor,
  useSensor,
  useSensors,
  type DragEndEvent,
  type DragStartEvent,
} from '@dnd-kit/core'
import { useQuery } from '@tanstack/react-query'
import { Plus, Search } from 'lucide-react'
import { useEffect, useMemo, useState } from 'react'
import { api } from '../../api/jobs'
import type { BoardCard, BoardFilters, ColumnKey, VerdictFilter } from '../../api/types'
import { Button3D } from '../../components/Button3D'
import { inputClass } from '../../components/Field'
import { Window } from '../../components/Window'
import { NARROW, useMediaQuery } from '../../hooks/useMediaQuery'
import { VERDICT_FILTERS } from '../../labels'
import { BoardColumnView } from './BoardColumnView'
import { JobCardPreview } from './JobCard'
import { announcements, columnCoordinates, instructions } from './keyboard'
import { useBoard } from './useBoard'
import styles from './BoardWindow.module.css'

type Props = {
  filters: BoardFilters
  onFiltersChange: (change: Partial<BoardFilters>) => void
  onOpenJob: (id: number) => void
  onNewJob: () => void
  onError: (message: string) => void
  focusRequest: { column: ColumnKey; at: number } | null
  /** Column shown on narrow screens, where columns become tabs. */
  tab: ColumnKey
  onTabChange: (column: ColumnKey) => void
}

function useDebounced<T>(value: T, delay: number): T {
  const [debounced, setDebounced] = useState(value)
  useEffect(() => {
    const timer = window.setTimeout(() => setDebounced(value), delay)
    return () => window.clearTimeout(timer)
  }, [value, delay])
  return debounced
}

export function BoardWindow({
  filters,
  onFiltersChange,
  onOpenJob,
  onNewJob,
  onError,
  focusRequest,
  tab,
  onTabChange,
}: Props) {
  const narrow = useMediaQuery(NARROW)
  const [active, setActive] = useState<{ card: BoardCard; column: ColumnKey } | null>(null)
  const [search, setSearch] = useState(filters.q)
  const debouncedSearch = useDebounced(search, 250)
  const { board, move, favorite, loadMore } = useBoard(filters, onError)
  const sources = useQuery({ queryKey: ['sources'], queryFn: api.sources, staleTime: Infinity })

  useEffect(() => {
    if (debouncedSearch !== filters.q) onFiltersChange({ q: debouncedSearch })
  }, [debouncedSearch, filters.q, onFiltersChange])

  useEffect(() => {
    if (!focusRequest) return
    window.requestAnimationFrame(() => {
      const heading = document.getElementById(`column-${focusRequest.column}`)
      heading?.scrollIntoView({ behavior: 'smooth', block: 'nearest', inline: 'center' })
      heading?.focus()
    })
  }, [focusRequest])

  const sensors = useSensors(
    useSensor(PointerSensor, { activationConstraint: { distance: 6 } }),
    useSensor(KeyboardSensor, {
      coordinateGetter: columnCoordinates,
      keyboardCodes: { start: ['Space'], cancel: ['Escape'], end: ['Space'] },
    }),
  )

  const columns = useMemo(() => board.data?.columns ?? [], [board.data])
  const sourceLabels = useMemo(
    () => Object.fromEntries((sources.data ?? []).map((s) => [s.key, s.label])),
    [sources.data],
  )

  const handleMove = (card: BoardCard, from: ColumnKey, to: ColumnKey) => {
    if (from !== to) move.mutate({ card, from, to })
  }

  const handleDragStart = ({ active: started }: DragStartEvent) => {
    const data = started.data.current as { card: BoardCard; column: ColumnKey } | undefined
    setActive(data ?? null)
  }

  const handleDragEnd = ({ active: ended, over }: DragEndEvent) => {
    const data = ended.data.current as { card: BoardCard; column: ColumnKey } | undefined
    setActive(null)
    if (!data || !over) return
    handleMove(data.card, data.column, over.id as ColumnKey)
  }

  const toolbar = (
    <>
      <label className={styles.search}>
        <Search size={16} aria-hidden />
        <span className="visually-hidden">Buscar por cargo ou empresa</span>
        <input
          className={inputClass}
          type="search"
          placeholder="Buscar cargo ou empresa"
          value={search}
          onChange={(event) => setSearch(event.target.value)}
        />
      </label>
      <label className={styles.source}>
        <span className="visually-hidden">Filtrar por fonte</span>
        <select
          className={inputClass}
          value={filters.source}
          onChange={(event) => onFiltersChange({ source: event.target.value })}
        >
          <option value="">Todas as fontes</option>
          {(sources.data ?? []).map((source) => (
            <option key={source.key} value={source.key}>
              {source.label}
            </option>
          ))}
        </select>
      </label>
      <label className={styles.source}>
        <span className="visually-hidden">Filtrar por veredito</span>
        <select
          className={inputClass}
          value={filters.verdict}
          onChange={(event) => onFiltersChange({ verdict: event.target.value as VerdictFilter })}
        >
          {VERDICT_FILTERS.map((option) => (
            <option key={option.value} value={option.value}>
              {option.label}
            </option>
          ))}
        </select>
      </label>
      <Button3D className={styles.newJob} icon={<Plus size={16} />} onClick={onNewJob}>
        Nova vaga
      </Button3D>
    </>
  )

  const loadingColumn = loadMore.isPending ? loadMore.variables?.column : undefined
  const columnViews = columns.map((column) => (
    <BoardColumnView
      key={column.key}
      column={column}
      columns={columns}
      sourceLabels={sourceLabels}
      draggable={!narrow}
      loadingMore={loadingColumn === column.key}
      hidden={narrow ? column.key !== tab : undefined}
      onOpen={onOpenJob}
      onMove={handleMove}
      onToggleFavorite={(card) => favorite.mutate({ id: card.id, value: !card.is_favorite })}
      onLoadMore={(c) => loadMore.mutate({ column: c.key, page: c.page + 1 })}
    />
  ))

  return (
    <Window title="Quadro de vagas" maximized toolbar={toolbar} bodyClassName={styles.body}>
      {board.isPending && <p className={styles.message}>Carregando o quadro…</p>}
      {board.isError && (
        <div className={styles.message} role="alert">
          <p>Não deu para carregar o quadro: {board.error.message}</p>
          <Button3D variant="secondary" onClick={() => board.refetch()}>
            Tentar de novo
          </Button3D>
        </div>
      )}
      {board.isSuccess &&
        (narrow ? (
          <div className={styles.narrow}>
            <div className={styles.tabs} role="tablist" aria-label="Colunas do quadro">
              {columns.map((column) => (
                <button
                  key={column.key}
                  type="button"
                  role="tab"
                  id={`tab-${column.key}`}
                  aria-selected={tab === column.key}
                  aria-controls={`panel-${column.key}`}
                  className={styles.tab}
                  onClick={() => onTabChange(column.key)}
                >
                  {column.title}
                  <span className={styles.tabCount}>{column.total}</span>
                </button>
              ))}
            </div>
            {columnViews}
          </div>
        ) : (
          <DndContext
            sensors={sensors}
            onDragStart={handleDragStart}
            onDragEnd={handleDragEnd}
            onDragCancel={() => setActive(null)}
            accessibility={{
              announcements: announcements(columns),
              screenReaderInstructions: instructions,
            }}
          >
            <div className={styles.columns}>{columnViews}</div>
            <DragOverlay>
              {active && (
                <JobCardPreview
                  card={active.card}
                  column={active.column}
                  columns={columns}
                  sourceLabel={sourceLabels[active.card.source] ?? active.card.source}
                  onMove={() => {}}
                  onToggleFavorite={() => {}}
                />
              )}
            </DragOverlay>
          </DndContext>
        ))}
    </Window>
  )
}
