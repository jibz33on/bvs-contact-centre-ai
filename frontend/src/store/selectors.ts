// Read-only questions about the state. Components use these instead of
// filtering tickets themselves, so the rules live in one place.
import { findApplication } from '../data/applications'
import type { Application, CaseState, Ticket } from './types'

export type TicketTab = 'all' | 'needs-action' | 'high' | 'overdue' | 'resolved-by-ai'

export const TICKET_TABS: ReadonlyArray<{ id: TicketTab; label: string }> = [
  { id: 'all', label: 'All' },
  { id: 'needs-action', label: 'Needs action' },
  { id: 'high', label: 'High priority' },
  { id: 'overdue', label: 'Overdue' },
  { id: 'resolved-by-ai', label: 'Resolved by AI' },
]

export const needsAction = (ticket: Ticket): boolean => ticket.status === 'Open'

export const isOverdue = (ticket: Ticket): boolean => ticket.due.startsWith('Overdue')

const TAB_RULES: Record<TicketTab, (ticket: Ticket) => boolean> = {
  all: () => true,
  'needs-action': needsAction,
  high: (t) => t.priority === 'High' && t.status !== 'Resolved',
  overdue: isOverdue,
  'resolved-by-ai': (t) => t.status === 'Resolved by AI',
}

export function customerName(ticket: Ticket): string {
  return findApplication(ticket.ref)?.name ?? 'Unknown customer'
}

export function filterTickets(state: CaseState, tab: TicketTab, query = ''): Ticket[] {
  const q = query.trim().toLowerCase()
  const matchesQuery = (t: Ticket) =>
    !q || [t.id, t.ref, t.subject, customerName(t)].some((value) => value.toLowerCase().includes(q))
  return state.tickets.filter((t) => TAB_RULES[tab](t) && matchesQuery(t))
}

export function findTicket(
  state: CaseState,
  id: string,
): { ticket: Ticket; application: Application } | undefined {
  const ticket = state.tickets.find((t) => t.id === id)
  const application = ticket && findApplication(ticket.ref)
  return ticket && application ? { ticket, application } : undefined
}

export function unseenCount(state: CaseState): number {
  return Math.max(0, state.events.length - state.seenEvents)
}
