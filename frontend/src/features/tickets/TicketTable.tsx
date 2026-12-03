import { Link } from 'react-router'
import { customerName, isOverdue } from '../../store/selectors'
import type { Ticket } from '../../store/types'
import { PriorityPill, StatusPill } from '../../ui/Pill'

export function TicketTable({ tickets }: { tickets: Ticket[] }) {
  if (tickets.length === 0) {
    return <p className="empty">No tickets match this view.</p>
  }

  return (
    <div className="table-wrap">
      <table className="table">
        <thead>
          <tr>
            <th>Ticket</th>
            <th>Customer</th>
            <th>Category</th>
            <th>Priority</th>
            <th>Team</th>
            <th>Status</th>
            <th>Due</th>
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
                {customerName(t)}
                <div className="muted small">{t.ref}</div>
              </td>
              <td>{t.category}</td>
              <td>
                <PriorityPill priority={t.priority} />
              </td>
              <td>{t.team}</td>
              <td>
                <StatusPill status={t.status} />
              </td>
              <td className={isOverdue(t) ? 'text-bad' : 'muted'}>{t.due}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}
