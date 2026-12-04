import { useEffect, useMemo } from 'react'
import { NavLink, Outlet } from 'react-router'
import { useCase } from '../store/caseContext'
import { documentsNeedingReview } from '../store/documentSelectors'
import { needsAction } from '../store/selectors'
import { useToday } from '../store/useToday'
import { Icon, type IconName } from '../ui/Icon'

const LINKS: ReadonlyArray<{ to: string; label: string; icon: IconName }> = [
  { to: 'dashboard', label: 'Dashboard', icon: 'dashboard' },
  { to: 'tickets', label: 'Tickets', icon: 'tickets' },
  { to: 'documents', label: 'Documents', icon: 'documents' },
  { to: 'how-it-works', label: 'How it works', icon: 'info' },
]

export function StaffLayout() {
  const { state, dispatch } = useCase()
  const today = useToday()
  const counts: Record<string, number> = useMemo(
    () => ({ tickets: state.tickets.filter(needsAction).length, documents: documentsNeedingReview(state, today) }),
    [state, today],
  )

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
            {counts[link.to] > 0 && <span className="count">{counts[link.to]}</span>}
          </NavLink>
        ))}
      </nav>
      <main id="main" tabIndex={-1} className="staff-main">
        <Outlet />
      </main>
    </div>
  )
}
