import type { ReactNode } from 'react'
import styles from './EmptyState.module.css'

export function EmptyState({ icon, children }: { icon: ReactNode; children: ReactNode }) {
  return (
    <div className={styles.empty}>
      <span className={styles.icon} aria-hidden>
        {icon}
      </span>
      <p>{children}</p>
    </div>
  )
}
