import { dueLabel } from '../../lib/triage'
import type { Ticket } from '../../store/types'
import { useNow } from '../../store/useToday'
import { Icon } from '../../ui/Icon'

/** What the automation did when the call ended, read from the ticket it created. */
export function CallOutcome({ ticket }: { ticket: Ticket }) {
  const steps = ticket.timeline.map((t) => t.text)
  const now = useNow()
  return (
    <section className="call-outcome" aria-label="Done automatically">
      <b>Done automatically</b>
      <ul>
        {steps.map((text) => (
          <li key={text}>
            <Icon name="check" size={16} /> {text}
          </li>
        ))}
        <li>
          <Icon name="status" size={16} />{' '}
          {ticket.status === 'Open' ? `Call-back due ${dueLabel(ticket, now)}, open for the ${ticket.team}` : `Ticket is now ${ticket.status.toLowerCase()}`}
        </li>
      </ul>
    </section>
  )
}
