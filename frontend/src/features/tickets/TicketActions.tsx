import { clockTime, newId } from '../../lib/clock'
import { useCase } from '../../store/caseContext'
import type { Team, Ticket } from '../../store/types'

const TEAMS: readonly Team[] = ['Visa team', 'Documents', 'Appointments', 'Finance', 'Front desk']

export function TicketActions({ ticket }: { ticket: Ticket }) {
  const { dispatch } = useCase()
  const link = `/staff/tickets/${ticket.id}`

  function reassign(team: Team) {
    const at = clockTime()
    dispatch({ type: 'ticketReassigned', id: ticket.id, team, at })
    dispatch({ type: 'eventLogged', event: { id: newId(), text: `#${ticket.id} reassigned to ${team}`, at, link } })
  }

  function resolve() {
    const at = clockTime()
    dispatch({ type: 'ticketResolved', id: ticket.id, at, messageId: newId() })
    dispatch({ type: 'eventLogged', event: { id: newId(), text: `#${ticket.id} resolved by ${ticket.team}`, at, link } })
  }

  const isClosed = ticket.status === 'Resolved' || ticket.status === 'Resolved by AI'
  return (
    <div className="ticket-actions">
      <label>
        <span className="small muted">Team</span>
        <select value={ticket.team} onChange={(e) => reassign(e.target.value as Team)} disabled={isClosed}>
          {TEAMS.map((team) => (
            <option key={team}>{team}</option>
          ))}
        </select>
      </label>
      <button type="button" className="btn" onClick={resolve} disabled={isClosed}>
        Mark resolved
      </button>
    </div>
  )
}
