import * as Dialog from '@radix-ui/react-dialog'
import { useState, type ReactNode } from 'react'
import { Window } from './Window'
import styles from './DialogWindow.module.css'

type Props = {
  open: boolean
  onOpenChange: (open: boolean) => void
  title: ReactNode
  children: ReactNode
  footer?: ReactNode
  size?: 'small' | 'large'
}

/** A window that opens over the desktop; Radix handles focus, Esc and screen readers. */
export function DialogWindow({
  open,
  onOpenChange,
  title,
  children,
  footer,
  size = 'large',
}: Props) {
  const [maximized, setMaximized] = useState(false)
  return (
    <Dialog.Root open={open} onOpenChange={onOpenChange}>
      <Dialog.Portal>
        <Dialog.Overlay className={styles.overlay} />
        <Dialog.Content
          className={[styles.content, styles[size], maximized && styles.maximized]
            .filter(Boolean)
            .join(' ')}
          aria-describedby={undefined}
        >
          <Window
            title={title}
            TitleAs={Dialog.Title}
            onClose={() => onOpenChange(false)}
            fill
            maximized={maximized}
            onToggleMaximize={size === 'large' ? () => setMaximized((m) => !m) : undefined}
            footer={footer}
          >
            {children}
          </Window>
        </Dialog.Content>
      </Dialog.Portal>
    </Dialog.Root>
  )
}
