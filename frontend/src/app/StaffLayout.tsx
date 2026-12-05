import { useEffect, useMemo } from 'react'
import { NavLink, Outlet } from 'react-router'
import { useCase } from '../store/caseContext'
import { documentsNeedingReview } from '../store/documentSelectors'
import { needsAction } from '../store/selectors'
import { useNow, useToday } from '../store/useToday'
import { Icon, type IconName } from '../ui/Icon'

const SIMULATED_HOURS = 3

const LINKS: ReadonlyArray<{ to: string; label: string; icon: IconName }> = [
  { to: 'dashboard', label: 'Dashboard', icon: 'dashboard' },
  { to: 'tickets', label: 'Tickets', icon: 'tickets' },
  { to: 'documents', label: 'Documents', icon: 'documents' },
  { to: 'how-it-works', label: 'How it works', icon: 'info' },
]

export function StaffLayout() {
  const { state, dispatch } = useCase()
  const today = useToday()
  const now = useNow()
  const counts: Record<string, number> = useMemo(
    () => ({ tickets: state.tickets.filter(needsAction).length, documents: documentsNeedingReview(state, today) }),
    [state, today],
  )

  // The overdue rule runs whenever staff are looking: on arrival and every minute after.
  useEffect(() => {
    dispatch({ type: 'overdueChecked', now: now.toISOString() })
  }, [now, dispatch])

  function simulateLater() {
    dispatch({ type: 'timeSkipped', hours: SIMULATED_HOURS, now: new Date().toISOString() })
  }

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
        <button
          type="button"
          className="btn btn-quiet demo-skip"
          onClick={simulateLater}
          title="Demo only: moves every open deadline back, so overdue tickets escalate now"
        >
          <Icon name="status" size={16} />
          <span>Simulate {SIMULATED_HOURS} hours later</span>
        </button>
      </nav>
      <main id="main" tabIndex={-1} className="staff-main">
        <Outlet />
      </main>
    </div>
  )
}
