import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { api } from '../../api/jobs'
import type { Board, BoardCard, BoardFilters, ColumnKey } from '../../api/types'

export const boardKey = (filters: BoardFilters) => ['board', filters] as const

type MoveArgs = { card: BoardCard; from: ColumnKey; to: ColumnKey }

/** Moves the card on screen at once; the API has the last word (see onError and onSettled). */
function moveInBoard(board: Board, { card, from, to }: MoveArgs): Board {
  const target = board.columns.find((c) => c.key === to)
  if (!target) return board
  return {
    columns: board.columns.map((column) => {
      if (column.key === from) {
        return {
          ...column,
          total: column.total - 1,
          cards: column.cards.filter((c) => c.id !== card.id),
        }
      }
      if (column.key === to) {
        return {
          ...column,
          total: column.total + 1,
          cards: [{ ...card, status: target.drop_status }, ...column.cards],
        }
      }
      return column
    }),
  }
}

function patchCard(board: Board, id: number, change: Partial<BoardCard>): Board {
  return {
    columns: board.columns.map((column) => ({
      ...column,
      cards: column.cards.map((c) => (c.id === id ? { ...c, ...change } : c)),
    })),
  }
}

export function useBoard(filters: BoardFilters, onError: (message: string) => void) {
  const client = useQueryClient()
  const key = boardKey(filters)

  const board = useQuery({ queryKey: key, queryFn: () => api.board(filters) })

  const invalidate = () => client.invalidateQueries({ queryKey: ['board'] })

  const move = useMutation({
    mutationFn: ({ card, to }: MoveArgs) => {
      const target = board.data?.columns.find((c) => c.key === to)
      if (!target) throw new Error('Coluna desconhecida')
      return api.setStatus(card.id, target.drop_status)
    },
    onMutate: async (args) => {
      await client.cancelQueries({ queryKey: key })
      const previous = client.getQueryData<Board>(key)
      if (previous) client.setQueryData(key, moveInBoard(previous, args))
      return { previous }
    },
    onError: (error, _args, context) => {
      // The API refused: the card goes back to where it was.
      if (context?.previous) client.setQueryData(key, context.previous)
      onError(`Não deu para mover: ${error.message}`)
    },
    onSettled: (_data, _error, { card }) => {
      invalidate()
      client.invalidateQueries({ queryKey: ['job', card.id] })
    },
  })

  const favorite = useMutation({
    mutationFn: ({ id, value }: { id: number; value: boolean }) => api.setFavorite(id, value),
    onMutate: async ({ id, value }) => {
      await client.cancelQueries({ queryKey: key })
      const previous = client.getQueryData<Board>(key)
      if (previous) client.setQueryData(key, patchCard(previous, id, { is_favorite: value }))
      return { previous }
    },
    onError: (error, _args, context) => {
      if (context?.previous) client.setQueryData(key, context.previous)
      onError(`Não deu para atualizar a favorita: ${error.message}`)
    },
    onSettled: (_data, _error, { id }) => {
      invalidate()
      client.invalidateQueries({ queryKey: ['job', id] })
    },
  })

  const loadMore = useMutation({
    mutationFn: ({ column, page }: { column: ColumnKey; page: number }) =>
      api.boardColumnPage(filters, column, page),
    onSuccess: (result) => {
      const extra = result.columns[0]
      client.setQueryData<Board>(key, (current) =>
        current
          ? {
              columns: current.columns.map((column) =>
                column.key === extra.key
                  ? {
                      ...extra,
                      cards: [
                        ...column.cards,
                        ...extra.cards.filter((c) => !column.cards.some((o) => o.id === c.id)),
                      ],
                    }
                  : column,
              ),
            }
          : current,
      )
    },
    onError: (error) => onError(`Não deu para carregar mais vagas: ${error.message}`),
  })

  return { board, move, favorite, loadMore }
}
