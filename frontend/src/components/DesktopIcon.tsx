import type { ReactNode } from 'react'
import styles from './DesktopIcon.module.css'

type Props = { label: string; icon: ReactNode; onOpen: () => void; badge?: number }

/** Desktop shortcut: double click or Enter opens it, like a 90s desktop. */
export function DesktopIcon({ label, icon, onOpen, badge }: Props) {
  return (
    <button
      type="button"
      className={styles.icon}
      onDoubleClick={onOpen}
      onKeyDown={(event) => {
        if (event.key === 'Enter') {
          event.preventDefault()
          onOpen()
        }
      }}
      title={`${label} (duplo clique)`}
    >
      <span className={styles.glyph} aria-hidden>
        {icon}
        {badge !== undefined && badge > 0 && <span className={styles.badge}>{badge}</span>}
      </span>
      <span className={styles.label}>{label}</span>
    </button>
  )
}
