// Read-only questions about the state. Components use these instead of
// filtering tickets themselves, so the rules live in one place.
import { APPLICATIONS } from '../data/applications'
import type { Application, CaseState, Message, Ticket } from './types'

// Chats the AI resolved never become tickets; the dashboard counts them instead.
export type TicketTab = 'all' | 'needs-action' | 'high' | 'overdue'

export const TICKET_TABS: ReadonlyArray<{ id: TicketTab; label: string }> = [
  { id: 'all', label: 'All' },
  { id: 'needs-action', label: 'Needs action' },
  { id: 'high', label: 'High priority' },
  { id: 'overdue', label: 'Overdue' },
]

export const needsAction = (ticket: Ticket): boolean => ticket.status === 'Open'

/** An open ticket past its deadline. Waiting or closed tickets have no running clock. */
export const isOverdue = (ticket: Ticket, now: Date): boolean =>
  ticket.status === 'Open' && ticket.dueAt !== null && Date.parse(ticket.dueAt) <= now.getTime()

/** Tickets the overdue rule has raised or sent to the supervisor, still open. */
export const isEscalated = (ticket: Ticket): boolean => ticket.status === 'Open' && ticket.escalation !== undefined

const TAB_RULES: Record<TicketTab, (ticket: Ticket, now: Date) => boolean> = {
  all: () => true,
  'needs-action': needsAction,
  high: (t) => t.priority === 'High' && t.status !== 'Resolved',
  overdue: isOverdue,
}

/** Applications with the changes made during the demo (e.g. moved appointments). */
export function allApplications(state: CaseState): Record<string, Application> {
  return Object.fromEntries(
    Object.entries(APPLICATIONS).map(([ref, app]) => [ref, { ...app, ...state.applicationChanges[ref] }]),
  )
}

export function filterTickets(state: CaseState, tab: TicketTab, query = '', category?: string, now = new Date()): Ticket[] {
  const q = query.trim().toLowerCase()
  const matchesQuery = (t: Ticket) =>
    !q || [t.id, t.ref ?? '', t.subject, t.customer].some((value) => value.toLowerCase().includes(q))
  const matchesCategory = (t: Ticket) => !category || t.category === category
  return state.tickets.filter((t) => TAB_RULES[tab](t, now) && matchesQuery(t) && matchesCategory(t))
}

export function findTicket(state: CaseState, id: string): { ticket: Ticket; application?: Application } | undefined {
  const ticket = state.tickets.find((t) => t.id === id)
  if (!ticket) return undefined
  return { ticket, application: ticket.ref ? allApplications(state)[ticket.ref] : undefined }
}

/** The ticket opened from the live chat shows the chat itself, so both sides read the same messages. */
export function conversationFor(state: CaseState, ticket: Ticket): Message[] {
  if (state.chat.memory.ticketId !== ticket.id) return ticket.conversation
  return state.chat.messages.flatMap((m) => (m.from === 'system' ? [] : [{ from: m.from, text: m.text }]))
}

/** Who has to act next on a ticket: the team, the customer, or nobody. */
export function nextOwner(ticket: Ticket): string | null {
  if (ticket.status === 'Open') return ticket.team
  if (ticket.status === 'Waiting on customer') return ticket.customer
  return null
}

/** Uploads from the chat that staff haven't opened Documents to see yet. */
export function newDocumentCount(state: CaseState): number {
  return state.newDocuments?.length ?? 0
}

export function unseenCount(state: CaseState): number {
  return Math.max(0, state.events.length - state.seenEvents)
}
