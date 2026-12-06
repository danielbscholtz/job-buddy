import type { ButtonHTMLAttributes, ReactNode } from 'react'
import styles from './Button3D.module.css'

type Props = ButtonHTMLAttributes<HTMLButtonElement> & {
  variant?: 'primary' | 'secondary'
  icon?: ReactNode
}

/** Button with a fixed base and a face 2px above it that sinks when pressed. */
export function Button3D({ variant = 'primary', icon, children, className, ...rest }: Props) {
  const classes = [styles.btn, variant === 'secondary' && styles.secondary, className]
  return (
    <button type="button" className={classes.filter(Boolean).join(' ')} {...rest}>
      <span>
        {icon}
        {children}
      </span>
    </button>
  )
}
