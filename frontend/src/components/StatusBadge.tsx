import type { JobStatus } from '../api/types'
import { STATUS_LABEL } from '../labels'
import styles from './StatusBadge.module.css'

export function StatusBadge({ status }: { status: JobStatus }) {
  return <span className={`${styles.badge} ${styles[status]}`}>{STATUS_LABEL[status]}</span>
}
