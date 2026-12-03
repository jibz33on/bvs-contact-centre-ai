// Shapes shared by the whole app. The fixtures in src/data use them today;
// the real API will return the same shapes later.

export type Priority = 'High' | 'Medium' | 'Low'
export type Channel = 'Chat' | 'Phone' | 'Email' | 'Web upload'
export type TicketStatus = 'Open' | 'Waiting on customer' | 'Resolved by AI' | 'Resolved'
export type Team = 'Visa team' | 'Documents' | 'Appointments' | 'Finance' | 'Front desk'

/** A customer's application with the organisation (looked up by reference). */
export interface Application {
  ref: string
  name: string
  service: string
  status: string
  /** Index into APPLICATION_STEPS. */
  step: number
  blocker?: string
  email: string
  phone: string
  appointment?: string
  travelDate?: string
  daysOpen?: number
  previousContacts: number
}

export interface Message {
  from: 'customer' | 'ai' | 'agent'
  text: string
}

export interface TimelineEntry {
  text: string
  at: string
}

export interface Ticket {
  id: string
  subject: string
  ref: string
  channel: Channel
  category: string
  priority: Priority
  team: Team
  status: TicketStatus
  /** Plain-language SLA text, e.g. "in 3 h 10 m" or "Overdue 25 m". */
  due: string
  nextAction: string
  /** How sure the AI was about the category, 0..1. */
  confidence: number
  /** Why the AI classified and routed it this way. */
  reason: string
  /** The automation rule that fired. */
  rule: string
  conversation: Message[]
  timeline: TimelineEntry[]
  draftReply?: string
  documentId?: string
}

/** Something the automation did, shown as live activity and the "new" badge. */
export interface ActivityEvent {
  id: string
  text: string
  at: string
  link?: string
}

export interface CaseState {
  version: number
  tickets: Ticket[]
  events: ActivityEvent[]
  /** How many events staff have already seen (drives the "N new" badge). */
  seenEvents: number
}

export type CaseAction =
  | { type: 'reset' }
  | { type: 'eventLogged'; event: ActivityEvent }
  | { type: 'eventsSeen' }
  | { type: 'ticketCreated'; ticket: Ticket }
  | { type: 'ticketUpdated'; id: string; changes: Partial<Omit<Ticket, 'id'>> }
