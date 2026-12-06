import { X } from 'lucide-react'
import { useEffect } from 'react'
import styles from './Notice.module.css'

export type NoticeTone = 'error' | 'info'

type Props = { message: string | null; tone?: NoticeTone; onDismiss: () => void }

/** Short message in a small window at the bottom, read aloud by screen readers. */
export function Notice({ message, tone = 'error', onDismiss }: Props) {
  useEffect(() => {
    if (!message) return
    const timer = window.setTimeout(onDismiss, 6000)
    return () => window.clearTimeout(timer)
  }, [message, onDismiss])

  return (
    <div
      className={styles.region}
      role={tone === 'error' ? 'alert' : 'status'}
      aria-live={tone === 'error' ? 'assertive' : 'polite'}
    >
      {message && (
        <div className={[styles.notice, tone === 'info' && styles.info].filter(Boolean).join(' ')}>
          <p>{message}</p>
          <button type="button" onClick={onDismiss} aria-label="Fechar aviso">
            <X size={16} />
          </button>
        </div>
      )}
    </div>
  )
}
