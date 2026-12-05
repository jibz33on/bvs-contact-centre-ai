import type { Team, Ticket } from '../store/types'

function isTicket(value: unknown): value is Ticket {
  if (typeof value !== 'object' || value === null) return false
  const ticket = value as Record<string, unknown>
  return (
    typeof ticket.id === 'string' && ticket.persistent === true &&
    typeof ticket.subject === 'string' && typeof ticket.customer === 'string' &&
    typeof ticket.category === 'string' && typeof ticket.rule === 'string' &&
    typeof ticket.reason === 'string' && typeof ticket.nextAction === 'string' &&
    typeof ticket.revision === 'string' &&
    ['High', 'Medium', 'Low'].includes(String(ticket.priority)) &&
    ['Visa team', 'Front desk', 'Finance'].includes(String(ticket.team)) &&
    ['Open', 'Waiting on customer', 'Resolved by AI', 'Resolved'].includes(String(ticket.status)) &&
    (typeof ticket.dueAt === 'string' || ticket.dueAt === null) &&
    Array.isArray(ticket.timeline) && ticket.timeline.every(event =>
      typeof event === 'object' && event !== null && typeof event.text === 'string' && typeof event.at === 'string') &&
    Array.isArray(ticket.conversation) && ticket.conversation.every(message =>
      typeof message === 'object' && message !== null && typeof message.text === 'string' && ['customer', 'ai', 'agent'].includes(message.from))
  )
}

export async function loadSharedTickets(): Promise<Ticket[]> {
  const response = await fetch('/api/tickets', { cache: 'no-store' })
  if (!response.ok) throw new Error('Shared tickets are temporarily unavailable')
  const data: unknown = await response.json()
  if (!Array.isArray(data) || !data.every(isTicket)) throw new Error('Unexpected shared ticket response')
  return data
}

export async function saveTicketAction(id: string, update: { team?: Team; status?: 'Resolved'; reply?: string }): Promise<Ticket> {
  const response = await fetch(`/api/tickets/${encodeURIComponent(id)}`, {
    method: 'PATCH',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(update),
  })
  if (!response.ok) throw new Error('The ticket update could not be saved. Please try again.')
  const data: unknown = await response.json()
  if (!isTicket(data)) throw new Error('Unexpected shared ticket response')
  return data
}
