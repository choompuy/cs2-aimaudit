import { Select } from './Controls'
import { Suspense, useEffect } from 'react'
import { NavLink, Outlet } from 'react-router-dom'
import { useAccounts, useSetActiveAccount } from '../lib/accounts'
import { useTranslations } from '../lib/i18n'
import { NavIcon } from './NavIcon'
import { PlayerAvatar } from './PlayerIdentity'
import { JobTray } from './JobTray'
import { JobToasts } from './JobToasts'

const nav = [
  { to: '/', icon: 'dashboard', key: 'nav_dashboard', fallback: 'Dashboard' },
  { to: '/matches', icon: 'matches', key: 'nav_matches', fallback: 'Matches' },
  { to: '/aim', icon: 'aim', key: 'nav_shooting', fallback: 'Aim' },
  { to: '/duels', icon: 'duels', key: 'nav_duels', fallback: 'Duels' },
  { to: '/utility', icon: 'utility', key: 'nav_utility', fallback: 'Utility' },
  { to: '/impact', icon: 'impact', key: 'nav_impact', fallback: 'Impact' },
  { to: '/maps', icon: 'maps', key: 'nav_maps', fallback: 'Maps' },
  { to: '/progress', icon: 'progress', key: 'nav_progress', fallback: 'Progress' },
]

export function AppShell() {
  const accounts = useAccounts()
  const setActive = useSetActiveAccount()
  const { t } = useTranslations()
  const activeEntry = accounts.data?.accounts.find((account) => account.steam_id64 === accounts.data?.active)
  const activeName = activeEntry?.name || accounts.data?.active || '?'

  // popovers built on <details class="filter-popover"> close on an outside click or Escape
  useEffect(() => {
    // measure a popover panel and flag the edge flips it needs
    const measurePanel = (el: HTMLDetailsElement) => {
      const panel = el.querySelector<HTMLElement>('.filter-panel')
      if (!panel) return
      // always measure from the natural anchor: stale flip classes would make
      // the rect reflect the flipped position and the classes would oscillate
      el.classList.remove('panel-drop-up', 'panel-drop-left', 'panel-drop-right')
      const rect = panel.getBoundingClientRect()
      el.classList.toggle('panel-drop-up', rect.bottom > window.innerHeight)
      el.classList.toggle('panel-drop-left', rect.right > window.innerWidth)
      el.classList.toggle('panel-drop-right', rect.left < 0)
    }
    // pre-compute the flips while the popover is still closed: open + measure +
    // close synchronously, so no paint happens in between and the panel appears
    // already in its final position on the real toggle
    const preflip = (target: EventTarget | null) => {
      if (!(target instanceof Element)) return
      const el = target.closest('summary')?.parentElement
      if (!(el instanceof HTMLDetailsElement) || !el.classList.contains('filter-popover') || el.open) return
      el.open = true
      measurePanel(el)
      el.open = false
    }
    const closeOutside = (event: PointerEvent) => {
      if (!(event.target instanceof Node)) return
      document.querySelectorAll<HTMLDetailsElement>('details.filter-popover[open]').forEach((el) => {
        if (!el.contains(event.target as Node)) el.open = false
      })
    }
    const closeOnEscape = (event: KeyboardEvent) => {
      if (event.key !== 'Escape') return
      document.querySelectorAll<HTMLDetailsElement>('details.filter-popover[open]').forEach((el) => {
        el.open = false
      })
    }
    const onToggle = (event: Event) => {
      const el = event.target
      if (el instanceof HTMLDetailsElement && el.classList.contains('filter-popover') && el.open) measurePanel(el)
    }
    const preflipOnPointer = (event: PointerEvent) => {
      if (event.button === 0) preflip(event.target)
    }
    const preflipOnKey = (event: KeyboardEvent) => {
      if (event.key === 'Enter' || event.key === ' ') preflip(event.target)
    }
    const remeasureOpen = () => {
      document.querySelectorAll<HTMLDetailsElement>('details.filter-popover[open]').forEach(measurePanel)
    }
    document.addEventListener('pointerdown', closeOutside)
    document.addEventListener('pointerdown', preflipOnPointer)
    document.addEventListener('keydown', closeOnEscape)
    document.addEventListener('keydown', preflipOnKey)
    document.addEventListener('toggle', onToggle, true)
    window.addEventListener('resize', remeasureOpen)
    window.addEventListener('scroll', remeasureOpen, true)
    return () => {
      document.removeEventListener('pointerdown', closeOutside)
      document.removeEventListener('pointerdown', preflipOnPointer)
      document.removeEventListener('keydown', closeOnEscape)
      document.removeEventListener('keydown', preflipOnKey)
      document.removeEventListener('toggle', onToggle, true)
      window.removeEventListener('resize', remeasureOpen)
      window.removeEventListener('scroll', remeasureOpen, true)
    }
  }, [])

  return (
    <div className="app-frame">
      <aside className="sidebar">
        <div className="nav-caption account-caption">{t('account_label', 'Account')}</div>
        <div className="account-bar">
          <PlayerAvatar steamId={accounts.data?.active ?? ''} name={activeName} />
          {accounts.data && accounts.data.accounts.length > 0 ? (
            <Select
              className="account-select-native"
              aria-label={t('account_label', 'Account')}
              value={accounts.data.active}
              disabled={setActive.isPending}
              onChange={(event) => setActive.mutate(event.target.value)}
            >
              {accounts.data.accounts.map((account) => (
                <option key={account.steam_id64} value={account.steam_id64}>
                  {account.name}
                </option>
              ))}
            </Select>
          ) : (
            <span className="account-empty">{t('account_none', 'No Steam accounts')}</span>
          )}
        </div>
        <div className="nav-caption">{t('nav_pages', 'Pages')}</div>
        <nav className="nav-list" aria-label={t('nav_pages', 'Pages')}>
          {nav.map((item) => (
            <NavLink key={item.to} to={item.to} end={item.to === '/'} className={({ isActive }) => `nav-link${isActive ? ' active' : ''}`}>
              <NavIcon name={item.icon} />
              {t(item.key, item.fallback)}
            </NavLink>
          ))}
        </nav>
        <div className="sidebar-bottom">
          <NavLink to="/settings" className={({ isActive }) => `nav-link${isActive ? ' active' : ''}`}>
            <NavIcon name="settings" />
            {t('nav_settings', 'Settings')}
          </NavLink>
        </div>
      </aside>
      <main className="main-area">
        <Suspense fallback={null}>
          <Outlet />
        </Suspense>
      </main>
      <JobTray />
      <JobToasts />
    </div>
  )
}
