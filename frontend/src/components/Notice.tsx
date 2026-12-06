import { X } from 'lucide-react'
import { useEffect } from 'react'
import styles from './Notice.module.css'

type Props = { message: string | null; onDismiss: () => void }

/** Short message in a small window at the bottom, read aloud by screen readers. */
export function Notice({ message, onDismiss }: Props) {
  useEffect(() => {
    if (!message) return
    const timer = window.setTimeout(onDismiss, 6000)
    return () => window.clearTimeout(timer)
  }, [message, onDismiss])

  return (
    <div className={styles.region} role="alert" aria-live="assertive">
      {message && (
        <div className={styles.notice}>
          <p>{message}</p>
          <button type="button" onClick={onDismiss} aria-label="Fechar aviso">
            <X size={16} />
          </button>
        </div>
      )}
    </div>
  )
}
