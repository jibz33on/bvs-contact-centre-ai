import { Link } from 'react-router'
import { dueLabel } from '../../lib/triage'
import { isOverdue } from '../../store/selectors'
import type { Ticket } from '../../store/types'
import { useNow } from '../../store/useToday'
import { EscalationPill, PriorityPill, StatusPill } from '../../ui/Pill'

export function TicketTable({ tickets }: { tickets: Ticket[] }) {
  const now = useNow()
  if (tickets.length === 0) {
    return <p className="empty">No tickets match this view.</p>
  }

  return (
    <div className="table-wrap">
      <table className="table">
        <thead>
          <tr>
            <th scope="col">Ticket</th>
            <th scope="col">Customer</th>
            <th scope="col" className="wide-only">Category</th>
            <th scope="col">Priority</th>
            <th scope="col" className="wide-only">Team</th>
            <th scope="col" className="wide-only">Status</th>
            <th scope="col">Due</th>
          </tr>
        </thead>
        <tbody>
          {tickets.map((t) => (
            <tr key={t.id}>
              <td>
                <Link to={`/staff/tickets/${t.id}`}>
                  <b>#{t.id}</b> {t.subject}
                </Link>
                <div className="muted small">{t.channel}</div>
              </td>
              <td>
                {t.customer}
                <div className="muted small">{t.ref ?? 'No reference'}</div>
              </td>
              <td className="wide-only">{t.category}</td>
              <td>
                <PriorityPill priority={t.priority} /> <EscalationPill escalation={t.escalation} />
              </td>
              <td className="wide-only">{t.team}</td>
              <td className="wide-only">
                <StatusPill status={t.status} />
              </td>
              <td className={`nowrap ${isOverdue(t, now) ? 'text-bad' : 'muted'}`}>{dueLabel(t, now)}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}
