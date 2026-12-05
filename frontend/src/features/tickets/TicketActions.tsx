import { useState } from 'react'
import { saveTicketAction } from '../../lib/ticketApi'
import { clockTime, newId } from '../../lib/clock'
import { useCase } from '../../store/caseContext'
import type { Team, Ticket } from '../../store/types'

const TEAMS: readonly Team[] = ['Visa team', 'Front desk', 'Finance']

export function TicketActions({ ticket }: { ticket: Ticket }) {
  const { dispatch } = useCase()
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const link = `/staff/tickets/${ticket.id}`

  async function reassign(team: Team) {
    setBusy(true)
    setError(null)
    try {
      const saved = ticket.persistent ? await saveTicketAction(ticket.id, { team }) : null
      const at = clockTime()
      if (!saved) dispatch({ type: 'ticketReassigned', id: ticket.id, team, at })
      dispatch({ type: 'eventLogged', event: { id: newId(), text: `#${ticket.id} reassigned to ${team}`, at, link } })
      if (saved) dispatch({ type: 'sharedTicketsLoaded', tickets: [saved] })
    } catch {
      setError('The change could not be saved. Please try again.')
    } finally {
      setBusy(false)
    }
  }

  async function resolve() {
    setBusy(true)
    setError(null)
    try {
      const saved = ticket.persistent ? await saveTicketAction(ticket.id, { status: 'Resolved' }) : null
      const at = clockTime()
      if (!saved) dispatch({ type: 'ticketResolved', id: ticket.id, at, messageId: newId() })
      dispatch({ type: 'eventLogged', event: { id: newId(), text: `#${ticket.id} resolved by ${ticket.team}`, at, link } })
      if (saved) dispatch({ type: 'sharedTicketsLoaded', tickets: [saved] })
    } catch {
      setError('The change could not be saved. Please try again.')
    } finally {
      setBusy(false)
    }
  }

  const isClosed = ticket.status === 'Resolved' || ticket.status === 'Resolved by AI'
  return (
    <div className="ticket-actions">
      <label>
        <span className="small muted">Team</span>
        <select value={ticket.team} onChange={(e) => void reassign(e.target.value as Team)} disabled={isClosed || busy}>
          {TEAMS.map((team) => (
            <option key={team}>{team}</option>
          ))}
        </select>
      </label>
      <button type="button" className="btn" onClick={() => void resolve()} disabled={isClosed || busy}>
        Mark resolved
      </button>
      {error && <p role="alert">{error}</p>}
    </div>
  )
}
