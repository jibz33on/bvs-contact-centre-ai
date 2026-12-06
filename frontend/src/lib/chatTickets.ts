// Turns a triage decision from the chat into a real ticket, plus the activity
// events staff see. One function, so every hand-off path creates the same thing.
import type { ActivityEvent, Application, CaseAction, Channel, Message, Priority, Ticket } from '../store/types'
import { deadlineFor, triage, type TriageReason, type TriageResult } from './triage'

/** Why a ticket was opened: the triage reasons, plus enquiries decided by the backend. */
export type TicketReason = TriageReason | 'new-enquiry' | 'case-lookup' | 'upload-failed' | 'document-check'

const SUBJECTS: Record<TicketReason, (app?: Application) => string> = {
  complaint: (app) => (app?.daysOpen ? `Delayed ${app.service.toLowerCase()} complaint` : 'Complaint from chat'),
  'urgent-travel': (app) => `Urgent travel, ${app?.service.toLowerCase() ?? 'application'} not ready`,
  human: () => 'Customer asked for a person',
  'unsupported-language': () => 'Message in Arabic',
  'not-understood': () => 'Chat the assistant could not understand',
  'new-enquiry': () => 'New enquiry from chat',
  'case-lookup': () => 'Find an application (no reference)',
  'upload-failed': (app) => `Customer couldn't upload a document${app ? ` for ${app.ref}` : ''}`,
  'document-check': (app) => `Passport needs a person to check${app ? ` for ${app.ref}` : ''}`,
  'document-failed': (app) => `Document check failed${app ? ` for ${app.ref}` : ''}`,
}

const REPLY_HOURS: Record<Priority, number> = { High: 2, Medium: 4, Low: 8 }
export const replyWithin = (priority: Priority) => `within ${REPLY_HOURS[priority]} hours`

export function nextTicketId(tickets: readonly Ticket[]): string {
  const highest = Math.max(0, ...tickets.filter(t => !t.persistent).map((t) => Number(t.id.replace(/^demo-/, ''))).filter(Number.isFinite))
  return `demo-${highest + 1}`
}

function replyBody(reason: TicketReason, result: TriageResult, app?: Application): string[] {
  if (result.team === 'Finance') {
    return ['I am sorry for the wait for your refund.', 'I am checking the payment date and will confirm it today.']
  }
  if (reason === 'complaint' && app?.blocker) {
    return [
      `I am sorry for the delay to your application ${app.ref}.`,
      `It is on hold only because we are missing your ${app.blocker}.`,
      'Once you send it, we will prioritise your application and update you within 24 hours.',
    ]
  }
  if (reason === 'complaint') {
    return [`I am sorry about your experience with application ${app?.ref ?? ''}.`, 'I am looking into it and will update you within 24 hours.']
  }
  if (reason === 'document-failed') {
    return ['Thank you for sending your documents.', 'One of them did not pass our checks, so I will tell you exactly what we need to continue.']
  }
  if (reason === 'case-lookup') {
    return ['Thank you for the details you shared in the chat.', 'I have found your application and can help from here.']
  }
  if (reason === 'urgent-travel') {
    return [
      `We have flagged your application ${app?.ref ?? ''} as urgent because of your travel date.`,
      'We are following it up today and will call you with an update.',
    ]
  }
  return ['Thank you for your patience.', 'I have read your chat and I am happy to help from here.']
}

export interface ChatTicketInput {
  reason: TicketReason
  ticketNumber?: string
  /** A decision already made by the backend; otherwise the browser triages the case. */
  triage?: TriageResult
  text: string
  customerName?: string
  application?: Application
  confidence: number | null
  tickets: readonly Ticket[]
  now: string
  newId: () => string
  /** Defaults to Chat. A phone ticket stores its transcript; a chat ticket shows the live chat instead. */
  channel?: Extract<Channel, 'Chat' | 'Phone'>
  conversation?: Message[]
  /** Shown on the ticket only, never in the activity log. */
  contactEmail?: string
  /** When the ticket is opened; its deadline counts from here. Defaults to now. */
  createdAt?: Date
}

/** "aisha@example.com" → "a•••@example.com", so the address is never shown in full. */
export function maskEmail(email: string): string {
  const [user, domain] = email.split('@')
  return user && domain ? `${user[0]}•••@${domain}` : '•••'
}

/**
 * The chat acknowledgement is local. Email delivery history comes from the backend.
 * Returns the ticket timeline line and the activity log line (which never holds the address).
 */
function acknowledgement(channel: Channel, app?: Application): { timeline: string; event: string } {
  if (channel === 'Phone') {
    const text = app ? `SMS acknowledgement sent to ${app.phone}` : 'Acknowledgement given on the call'
    return { timeline: text, event: text }
  }
  return { timeline: 'Acknowledgement shown in the chat', event: 'Acknowledgement shown in the chat' }
}

export function createChatTicket(input: ChatTicketInput): { ticket: Ticket; actions: CaseAction[] } {
  const { reason, application: app, now } = input
  const fromBackend: TicketReason[] = ['new-enquiry', 'case-lookup', 'upload-failed', 'document-check']
  const triageReason = fromBackend.includes(reason) ? 'human' : (reason as TriageReason)
  const result = input.triage ?? triage({ reason: triageReason, text: input.text, application: app })
  const id = input.ticketNumber ?? nextTicketId(input.tickets)
  const link = `/staff/tickets/${id}`
  const sure = input.confidence === null ? '' : ` · ${Math.round(input.confidence * 100)}%`
  const channel = input.channel ?? 'Chat'
  const ack = acknowledgement(channel, app)
  const steps = [
    `Ticket #${id} created from ${channel === 'Phone' ? 'a phone call' : 'chat'}`,
    `AI classified: ${result.category.toLowerCase()}${sure}`,
    `Priority ${result.priority}: ${result.rule}`,
    `Routed to ${result.team}`,
  ]

  const ticket: Ticket = {
    id,
    subject: SUBJECTS[reason](app),
    customer: input.customerName ?? app?.name ?? 'Website visitor',
    ref: app?.ref,
    channel,
    category: result.category,
    priority: result.priority,
    team: result.team,
    status: 'Open',
    dueAt: deadlineFor(result.priority, input.createdAt ?? new Date()),
    nextAction: result.nextAction,
    confidence: input.confidence,
    reason: result.reason,
    rule: result.rule,
    conversation: input.conversation ?? [],
    timeline: [...steps, ack.timeline].map((text) => ({ text, at: now })),
    replyBody: replyBody(reason, result, app),
    ...(input.contactEmail ? { contactEmail: input.contactEmail } : {}),
  }
  const events: CaseAction[] = [...steps, ack.event].map(
    (text): CaseAction => ({ type: 'eventLogged', event: { id: input.newId(), text, at: now, link } satisfies ActivityEvent }),
  )
  return { ticket, actions: [{ type: 'ticketCreated', ticket }, ...events] }
}
