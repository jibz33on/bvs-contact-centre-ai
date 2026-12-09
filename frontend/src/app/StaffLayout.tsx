import { useEffect, useMemo } from 'react'
import { NavLink, Outlet } from 'react-router'
import { useCase } from '../store/caseContext'
import { StaffDocumentsProvider } from '../store/StaffDocumentsProvider'
import { useStaffDocuments } from '../store/staffDocumentsContext'
import { needsAction, newDocumentCount } from '../store/selectors'
import { useNow } from '../store/useToday'
import { Icon, type IconName } from '../ui/Icon'

const LINKS: ReadonlyArray<{ to: string; label: string; icon: IconName }> = [
  { to: 'dashboard', label: 'Dashboard', icon: 'dashboard' },
  { to: 'tickets', label: 'Tickets', icon: 'tickets' },
  { to: 'documents', label: 'Documents', icon: 'documents' },
  { to: 'how-it-works', label: 'How it works', icon: 'info' },
]

export function StaffLayout() {
  return (
    <StaffDocumentsProvider>
      <StaffConsole />
    </StaffDocumentsProvider>
  )
}

function StaffConsole() {
  const { state, dispatch } = useCase()
  const now = useNow()
  const { data: documents } = useStaffDocuments()
  const newDocuments = newDocumentCount(state)
  const counts: Record<string, number> = useMemo(
    () => ({ tickets: state.tickets.filter(needsAction).length, documents: documents?.filter((d) => d.needsPerson).length ?? 0 }),
    [state.tickets, documents],
  )

  // The overdue rule runs whenever staff are looking: on arrival and every minute after.
  useEffect(() => {
    dispatch({ type: 'overdueChecked', now: now.toISOString() })
  }, [now, dispatch])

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
            {link.to === 'documents' && newDocuments > 0 && <span className="badge">{newDocuments} new</span>}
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
