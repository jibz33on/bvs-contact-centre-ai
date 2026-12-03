import { useEffect } from 'react'
import { NavLink, Outlet } from 'react-router'
import { useCase } from '../store/caseContext'
import { needsAction } from '../store/selectors'
import { Icon, type IconName } from '../ui/Icon'

const LINKS: ReadonlyArray<{ to: string; label: string; icon: IconName }> = [
  { to: 'dashboard', label: 'Dashboard', icon: 'dashboard' },
  { to: 'tickets', label: 'Tickets', icon: 'tickets' },
  { to: 'documents', label: 'Documents', icon: 'documents' },
  { to: 'how-it-works', label: 'How it works', icon: 'info' },
]

export function StaffLayout() {
  const { state, dispatch } = useCase()
  const openCount = state.tickets.filter(needsAction).length

  // Being on a staff page means the new activity has been seen.
  useEffect(() => {
    dispatch({ type: 'eventsSeen' })
  }, [state.events.length, dispatch])

  return (
    <div className="staff">
      <nav className="sidebar" aria-label="Staff console">
        {LINKS.map((link) => (
          <NavLink key={link.to} to={link.to}>
            <Icon name={link.icon} />
            <span>{link.label}</span>
            {link.to === 'tickets' && openCount > 0 && <span className="count">{openCount}</span>}
          </NavLink>
        ))}
      </nav>
      <main className="staff-main">
        <Outlet />
      </main>
    </div>
  )
}
