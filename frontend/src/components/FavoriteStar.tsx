import { Star } from 'lucide-react'
import styles from './FavoriteStar.module.css'

type Props = { active: boolean; onToggle: () => void; disabled?: boolean }

export function FavoriteStar({ active, onToggle, disabled }: Props) {
  return (
    <button
      type="button"
      className={`${styles.star} ${active ? styles.active : ''}`}
      aria-pressed={active}
      aria-label={active ? 'Remover dos favoritos' : 'Favoritar'}
      title={active ? 'Remover dos favoritos' : 'Favoritar'}
      disabled={disabled}
      onClick={(event) => {
        event.stopPropagation()
        onToggle()
      }}
      onPointerDown={(event) => event.stopPropagation()}
      onKeyDown={(event) => event.stopPropagation()}
    >
      <Star size={18} />
    </button>
  )
}
