import { FilePlus2, Inbox, LayoutGrid, MessagesSquare, Send } from 'lucide-react'
import { useCallback, useState } from 'react'
import type { BoardFilters, ColumnKey } from './api/types'
import { DesktopIcon } from './components/DesktopIcon'
import { MenuBar } from './components/MenuBar'
import { Notice } from './components/Notice'
import { BoardWindow } from './features/board/BoardWindow'
import { JobDetailDialog } from './features/job/JobDetailDialog'
import { NewJobDialog } from './features/job/NewJobDialog'
import { useTheme } from './hooks/useTheme'
import styles from './App.module.css'

const INITIAL_FILTERS: BoardFilters = {
  source: '',
  q: '',
  show_no_go: false,
  show_old_rejected: false,
}

export default function App() {
  const [theme, toggleTheme] = useTheme()
  const [filters, setFilters] = useState<BoardFilters>(INITIAL_FILTERS)
  const [openJobId, setOpenJobId] = useState<number | null>(null)
  const [newJobOpen, setNewJobOpen] = useState(false)
  const [notice, setNotice] = useState<string | null>(null)
  const [focusRequest, setFocusRequest] = useState<{ column: ColumnKey; at: number } | null>(null)

  const changeFilters = useCallback(
    (change: Partial<BoardFilters>) => setFilters((current) => ({ ...current, ...change })),
    [],
  )
  const showError = useCallback((message: string) => setNotice(message), [])
  const dismissNotice = useCallback(() => setNotice(null), [])
  const [tab, setTab] = useState<ColumnKey>('found')
  const focusColumn = (column: ColumnKey) => {
    setTab(column)
    setFocusRequest({ column, at: Date.now() })
  }

  return (
    <div className={styles.desktop}>
      <MenuBar
        filters={filters}
        onFiltersChange={changeFilters}
        onNewJob={() => setNewJobOpen(true)}
        theme={theme}
        onToggleTheme={toggleTheme}
      />
      <div className={styles.workspace}>
        <nav className={styles.icons} aria-label="Atalhos da área de trabalho">
          <DesktopIcon
            label="Quadro"
            icon={<LayoutGrid size={26} />}
            onOpen={() => focusColumn('found')}
          />
          <DesktopIcon
            label="Nova vaga"
            icon={<FilePlus2 size={26} />}
            onOpen={() => setNewJobOpen(true)}
          />
          <DesktopIcon
            label="Vagas novas"
            icon={<Inbox size={26} />}
            onOpen={() => focusColumn('found')}
          />
          <DesktopIcon
            label="Aplicadas"
            icon={<Send size={26} />}
            onOpen={() => focusColumn('applied')}
          />
          <DesktopIcon
            label="Entrevistas"
            icon={<MessagesSquare size={26} />}
            onOpen={() => focusColumn('interview')}
          />
        </nav>
        <main className={styles.windows}>
          <BoardWindow
            filters={filters}
            onFiltersChange={changeFilters}
            onOpenJob={setOpenJobId}
            onNewJob={() => setNewJobOpen(true)}
            onError={showError}
            focusRequest={focusRequest}
            tab={tab}
            onTabChange={setTab}
          />
        </main>
      </div>
      <JobDetailDialog jobId={openJobId} onClose={() => setOpenJobId(null)} onError={showError} />
      <NewJobDialog open={newJobOpen} onOpenChange={setNewJobOpen} onCreated={setOpenJobId} />
      <Notice message={notice} onDismiss={dismissNotice} />
    </div>
  )
}
