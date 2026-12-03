import { nextOwner } from '../../store/selectors'
import type { ChatMemory, Ticket } from '../../store/types'

/** What the assistant has captured so far, and who owes the next step on the case. */
export function CaseStrip({ memory, ticket }: { memory: ChatMemory; ticket?: Ticket }) {
  const owner = ticket && nextOwner(ticket)
  return (
    <div className="case-strip">
      <span className={memory.name ? 'got' : ''}>{memory.name ?? 'Name'}</span>
      <span className={memory.ref ? 'got' : ''}>{memory.ref ?? 'Reference'}</span>
      {ticket && (
        <span className="got">
          Ticket #{ticket.id} ·{' '}
          {owner === ticket.team
            ? `${ticket.team} replies ${ticket.due}`
            : owner
              ? 'Waiting for your reply'
              : 'Resolved'}
        </span>
      )}
    </div>
  )
}
