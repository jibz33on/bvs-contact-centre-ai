import { APPLICATION_STEPS } from '../../data/applications'
import type { Application, Ticket } from '../../store/types'
import { Card } from '../../ui/Card'

export function CustomerCard({ ticket, application }: { ticket: Ticket; application?: Application }) {
  if (!application) {
    return (
      <Card title="Customer">
        <p className="muted">{ticket.customer} · no application reference given yet.</p>
        {ticket.contactEmail && <p>Email shared in chat: {ticket.contactEmail}</p>}
      </Card>
    )
  }
  const rows: Array<[string, string | null | undefined]> = [
    ['Name', application.name],
    ['Reference', application.ref],
    ['Service', application.service],
    ['Stage', APPLICATION_STEPS[application.step]],
    ['Status', application.status],
    ['Waiting for', application.blocker],
    ['Appointment', application.appointment],
    ['Email', ticket.contactEmail ?? application.email],
    ['Phone', application.phone],
  ]
  return (
    <Card title="Customer record">
      <dl className="fields">
        {rows
          .filter(([, value]) => value)
          .map(([label, value]) => (
            <div key={label} className="field">
              <dt>{label}</dt>
              <dd>{value}</dd>
            </div>
          ))}
      </dl>
    </Card>
  )
}
