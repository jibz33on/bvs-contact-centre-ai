// Turns a triage decision from the chat into a real ticket, plus the activity
// events staff see. One function, so every hand-off path creates the same thing.
import type { ActivityEvent, Application, CaseAction, Priority, Ticket } from '../store/types'
import { dueText, triage, type TriageReason, type TriageResult } from './triage'

const SUBJECTS: Record<TriageReason, (app?: Application) => string> = {
  complaint: (app) => (app?.daysOpen ? `Delayed ${app.service.toLowerCase()} complaint` : 'Complaint from chat'),
  'urgent-travel': (app) => `Urgent travel, ${app?.service.toLowerCase() ?? 'application'} not ready`,
  human: () => 'Customer asked for a person',
  'unsupported-language': () => 'Message in Arabic',
  'not-understood': () => 'Chat the assistant could not understand',
}

const REPLY_HOURS: Record<Priority, number> = { High: 2, Medium: 4, Low: 8 }
export const replyWithin = (priority: Priority) => `within ${REPLY_HOURS[priority]} hours`

export function nextTicketId(tickets: readonly Ticket[]): string {
  const highest = Math.max(0, ...tickets.map((t) => Number(t.id)).filter(Number.isFinite))
  return String(highest + 1)
}

function replyBody(reason: TriageReason, result: TriageResult, app?: Application): string[] {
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
  if (reason === 'urgent-travel') {
    return [
      `We have flagged your application ${app?.ref ?? ''} as urgent because of your travel date.`,
      'We are following it up today and will call you with an update.',
    ]
  }
  return ['Thank you for your patience.', 'I have read your chat and I am happy to help from here.']
}

export interface ChatTicketInput {
  reason: TriageReason
  text: string
  customerName?: string
  application?: Application
  confidence: number | null
  tickets: readonly Ticket[]
  now: string
  newId: () => string
}

export function createChatTicket(input: ChatTicketInput): { ticket: Ticket; actions: CaseAction[] } {
  const { reason, application: app, now } = input
  const result = triage({ reason, text: input.text, application: app })
  const id = nextTicketId(input.tickets)
  const link = `/staff/tickets/${id}`
  const sure = input.confidence === null ? '' : ` · ${Math.round(input.confidence * 100)}%`
  const ack = app ? `Acknowledgement email sent to ${app.email}` : 'Acknowledgement shown in the chat'
  const steps = [
    `Ticket #${id} created from chat`,
    `AI classified: ${result.category.toLowerCase()}${sure}`,
    `Priority ${result.priority}: ${result.rule}`,
    `Routed to ${result.team}`,
    ack,
  ]

  const ticket: Ticket = {
    id,
    subject: SUBJECTS[reason](app),
    customer: input.customerName ?? app?.name ?? 'Website visitor',
    ref: app?.ref,
    channel: 'Chat',
    category: result.category,
    priority: result.priority,
    team: result.team,
    status: 'Open',
    due: dueText(result.priority),
    nextAction: result.nextAction,
    confidence: input.confidence,
    reason: result.reason,
    rule: result.rule,
    conversation: [],
    timeline: steps.map((text) => ({ text, at: now })),
    replyBody: replyBody(reason, result, app),
  }
  const events: CaseAction[] = steps.map(
    (text): CaseAction => ({ type: 'eventLogged', event: { id: input.newId(), text, at: now, link } satisfies ActivityEvent }),
  )
  return { ticket, actions: [{ type: 'ticketCreated', ticket }, ...events] }
}
