import { Maximize2, Minimize2, X } from 'lucide-react'
import type { ComponentType, ReactNode } from 'react'
import styles from './Window.module.css'

type Props = {
  title: ReactNode
  children: ReactNode
  /** Component that renders the title, e.g. Radix Dialog.Title for dialogs. */
  TitleAs?: ComponentType<{ className?: string; children: ReactNode }>
  onClose?: () => void
  /** Fill the parent (a maximized board or a dialog frame). */
  fill?: boolean
  maximized?: boolean
  onToggleMaximize?: () => void
  active?: boolean
  className?: string
  bodyClassName?: string
  toolbar?: ReactNode
  footer?: ReactNode
}

const DefaultTitle = ({ className, children }: { className?: string; children: ReactNode }) => (
  <h2 className={className}>{children}</h2>
)

export function Window({
  title,
  children,
  TitleAs = DefaultTitle,
  onClose,
  fill,
  maximized,
  onToggleMaximize,
  active = true,
  className,
  bodyClassName,
  toolbar,
  footer,
}: Props) {
  const classes = [
    styles.window,
    active && styles.active,
    (fill || maximized) && styles.fill,
    className,
  ]
  return (
    <section className={classes.filter(Boolean).join(' ')}>
      <header className={styles.titlebar}>
        <TitleAs className={styles.title}>{title}</TitleAs>
        <div className={styles.controls}>
          {onToggleMaximize && (
            <button
              type="button"
              className={styles.control}
              onClick={onToggleMaximize}
              aria-label={maximized ? 'Restaurar janela' : 'Maximizar janela'}
            >
              {maximized ? <Minimize2 size={14} /> : <Maximize2 size={14} />}
            </button>
          )}
          {onClose && (
            <button
              type="button"
              className={`${styles.control} ${styles.close}`}
              onClick={onClose}
              aria-label="Fechar janela"
            >
              <X size={16} />
            </button>
          )}
        </div>
      </header>
      {toolbar && <div className={styles.toolbar}>{toolbar}</div>}
      <div className={[styles.body, bodyClassName].filter(Boolean).join(' ')}>{children}</div>
      {footer && <footer className={styles.footer}>{footer}</footer>}
    </section>
  )
}
