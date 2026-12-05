import { dueLabel } from '../../lib/triage'
import { isOverdue, nextOwner } from '../../store/selectors'
import type { Ticket } from '../../store/types'
import { useNow } from '../../store/useToday'

/** The one line staff need first: who owes the next step, what it is, and by when. */
export function NextAction({ ticket }: { ticket: Ticket }) {
  const owner = nextOwner(ticket)
  const now = useNow()
  if (!owner) {
    return <div className="next-action next-done">Nothing left to do · {ticket.status}</div>
  }
  const onStaff = owner === ticket.team
  return (
    <div className={`next-action ${onStaff ? (isOverdue(ticket, now) ? 'next-late' : 'next-staff') : 'next-customer'}`}>
      <b>Next: {owner}</b> · {ticket.nextAction}
      {onStaff && <span> · due {dueLabel(ticket, now)}</span>}
    </div>
  )
}
