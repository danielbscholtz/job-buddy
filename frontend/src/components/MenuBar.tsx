import * as Menu from '@radix-ui/react-dropdown-menu'
import { Check, Moon, Sun } from 'lucide-react'
import type { ReactNode } from 'react'
import type { BoardFilters, VerdictFilter } from '../api/types'
import { VERDICT_FILTERS } from '../labels'
import { SyncButton } from '../features/sync/SyncButton'
import { useClock } from '../hooks/useClock'
import styles from './MenuBar.module.css'

type Props = {
  filters: BoardFilters
  onFiltersChange: (change: Partial<BoardFilters>) => void
  onNewJob: () => void
  onOpenRuns: () => void
  syncing: boolean
  onSync: () => void
  theme: 'light' | 'dark'
  onToggleTheme: () => void
}

function TopMenu({ label, children }: { label: string; children: ReactNode }) {
  return (
    <Menu.Root>
      <Menu.Trigger className={styles.trigger}>{label}</Menu.Trigger>
      <Menu.Portal>
        <Menu.Content className={styles.content} align="start" sideOffset={6}>
          {children}
        </Menu.Content>
      </Menu.Portal>
    </Menu.Root>
  )
}

function Toggle({
  checked,
  onChange,
  children,
}: {
  checked: boolean
  onChange: (value: boolean) => void
  children: ReactNode
}) {
  return (
    <Menu.CheckboxItem
      className={styles.item}
      checked={checked}
      onCheckedChange={onChange}
      onSelect={(event) => event.preventDefault()}
    >
      <Menu.ItemIndicator className={styles.indicator}>
        <Check size={14} />
      </Menu.ItemIndicator>
      {children}
    </Menu.CheckboxItem>
  )
}

export function MenuBar({
  filters,
  onFiltersChange,
  onNewJob,
  onOpenRuns,
  syncing,
  onSync,
  theme,
  onToggleTheme,
}: Props) {
  const clock = useClock()
  return (
    <header className={styles.bar}>
      <nav className={styles.left} aria-label="Menu principal">
        <span className={styles.brand}>Job Buddy</span>
        <TopMenu label="Vagas">
          <Menu.Item className={styles.item} onSelect={onNewJob}>
            Nova vaga…
          </Menu.Item>
          <Menu.Item className={styles.item} onSelect={onSync} disabled={syncing}>
            Buscar agora
          </Menu.Item>
          <Menu.Item className={styles.item} onSelect={onOpenRuns}>
            Coletas…
          </Menu.Item>
        </TopMenu>
        <TopMenu label="Filtros">
          <Menu.Label className={styles.label}>Veredito</Menu.Label>
          <Menu.RadioGroup
            value={filters.verdict}
            onValueChange={(value) => onFiltersChange({ verdict: value as VerdictFilter })}
          >
            {VERDICT_FILTERS.map((option) => (
              <Menu.RadioItem
                key={option.value}
                className={styles.item}
                value={option.value}
                onSelect={(event) => event.preventDefault()}
              >
                <Menu.ItemIndicator className={styles.indicator}>
                  <Check size={14} />
                </Menu.ItemIndicator>
                {option.label}
              </Menu.RadioItem>
            ))}
          </Menu.RadioGroup>
          <Menu.Separator className={styles.separator} />
          <Toggle
            checked={filters.show_old_rejected}
            onChange={(value) => onFiltersChange({ show_old_rejected: value })}
          >
            Mostrar recusas antigas
          </Toggle>
        </TopMenu>
        <TopMenu label="Sobre">
          <Menu.Label className={styles.label}>Job Buddy 0.1.0</Menu.Label>
          <Menu.Item className={styles.item} asChild>
            <a href="https://github.com/danielbscholtz/job-buddy" target="_blank" rel="noreferrer">
              Código no GitHub
            </a>
          </Menu.Item>
        </TopMenu>
      </nav>
      <div className={styles.right}>
        <SyncButton running={syncing} onSync={onSync} />
        <button
          type="button"
          className={styles.iconButton}
          onClick={onToggleTheme}
          aria-label={theme === 'light' ? 'Ativar modo noite quente' : 'Ativar modo claro'}
          title={theme === 'light' ? 'Modo noite quente' : 'Modo claro'}
        >
          {theme === 'light' ? <Moon size={16} /> : <Sun size={16} />}
        </button>
        <time className={styles.clock}>{clock}</time>
      </div>
    </header>
  )
}
