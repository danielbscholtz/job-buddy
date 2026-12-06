import { RefreshCw } from 'lucide-react'
import styles from './SyncButton.module.css'

type Props = { running: boolean; onSync: () => void }

/** Menu bar button; while a run is going it turns into an installer-style progress bar. */
export function SyncButton({ running, onSync }: Props) {
  if (running) {
    return (
      <div className={styles.progress} role="progressbar" aria-label="Buscando vagas">
        <span className={styles.label}>Buscando…</span>
        <span className={styles.track} aria-hidden>
          <span className={styles.blocks} />
        </span>
      </div>
    )
  }
  return (
    <button type="button" className={styles.button} onClick={onSync}>
      <RefreshCw size={14} aria-hidden />
      Buscar agora
    </button>
  )
}
