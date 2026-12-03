import { isOverdue, nextOwner } from '../../store/selectors'
import type { Ticket } from '../../store/types'

/** The one line staff need first: who owes the next step, what it is, and by when. */
export function NextAction({ ticket }: { ticket: Ticket }) {
  const owner = nextOwner(ticket)
  if (!owner) {
    return <div className="next-action next-done">Nothing left to do · {ticket.status}</div>
  }
  const onStaff = owner === ticket.team
  return (
    <div className={`next-action ${onStaff ? (isOverdue(ticket) ? 'next-late' : 'next-staff') : 'next-customer'}`}>
      <b>Next: {owner}</b> · {ticket.nextAction}
      {onStaff && <span> · due {ticket.due}</span>}
    </div>
  )
}
