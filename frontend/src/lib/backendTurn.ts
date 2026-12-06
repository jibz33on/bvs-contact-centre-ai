// Turns a backend chat reply into the same Turn the chat UI already renders:
// the reply text, chips, updated memory and the store actions (tickets, bookings).
// The backend decides; the browser only records what was decided. Pure, so it is unit-tested.
import type { Application, CaseAction, ChatMemory, Chip, Ticket } from '../store/types'
import type { Turn } from './assistant'
import type { BackendAction, ChatFailure, ChatReply } from './chatApi'
import { createChatTicket, maskEmail } from './chatTickets'
import { requestedUploadChip } from './uploads'

export interface BackendTurnContext {
  response: ChatReply
  text: string
  memory: ChatMemory
  applications: Readonly<Record<string, Application>>
  tickets: readonly Ticket[]
  now: string
  newId: () => string
}

type Escalation = Extract<BackendAction, { type: 'escalate' }>

function understoodLine(understood: ChatReply['understood']): string {
  if (!understood) return ''
  const flags = [understood.frustrated && 'frustrated', understood.urgent && 'urgent'].filter(Boolean)
  return [understood.label, ...flags].join(' · ')
}

function nextMemory(memory: ChatMemory, response: ChatReply): ChatMemory {
  const { name, ref, pending, offeredSlots } = response.memory
  return {
    ...memory,
    ticketId: response.meta.newSession || (memory.ref && memory.ref !== ref) ? undefined : memory.ticketId,
    sessionId: response.sessionId,
    name: name ?? undefined,
    ref: ref ?? undefined,
    pending: pending ?? undefined,
    offeredSlots: offeredSlots.length ? offeredSlots : undefined,
  }
}

function ticketFrom(escalation: Escalation, ctx: BackendTurnContext, memory: ChatMemory) {
  return createChatTicket({
    reason: escalation.reason,
    ticketNumber: escalation.ticketNumber ?? undefined,
    triage: {
      category: escalation.category,
      priority: escalation.priority,
      team: escalation.team,
      rule: escalation.rule,
      reason: escalation.why,
      nextAction: escalation.nextAction,
    },
    text: ctx.text,
    customerName: memory.name,
    application: memory.ref ? ctx.applications[memory.ref] : undefined,
    confidence: null,
    tickets: ctx.tickets,
    now: ctx.now,
    newId: ctx.newId,
    contactEmail: escalation.contactEmail ? maskEmail(escalation.contactEmail) : undefined,
    createdAt: escalation.createdAt ? new Date(escalation.createdAt) : undefined,
  })
}

/** The email the customer gave after the ticket opened, recorded on that ticket. */
function contactEmailUpdate(ticket: Ticket, email: string, now: string): CaseAction {
  return {
    type: 'ticketUpdated',
    id: ticket.id,
    changes: {
      contactEmail: maskEmail(email),
      timeline: [...ticket.timeline, { text: "Contact email provided", at: now }],
    },
  }
}

export function backendTurn(ctx: BackendTurnContext): Turn {
  const { response } = ctx
  let memory = nextMemory(ctx.memory, response)
  const actions: CaseAction[] = []
  const before: Chip[] = []
  const after: Chip[] = []

  for (const action of response.actions) {
    if (action.type === 'escalate') {
      if (!action.ticketNumber) continue
      const created = ticketFrom(action, ctx, memory)
      created.ticket.persistent = true
      if (action.dueAt !== undefined) created.ticket.dueAt = action.dueAt
      actions.push(...created.actions)
      memory = { ...memory, ticketId: created.ticket.id }
    } else if (action.type === 'contactEmail') {
      const ticket = ctx.tickets.find((t) => t.id === memory.ticketId)
      if (ticket) actions.push(contactEmailUpdate(ticket, action.email, ctx.now))
    } else if (action.type === 'appointmentBooked') {
      actions.push(
        { type: 'applicationUpdated', ref: action.ref, changes: { appointment: action.slot } },
        { type: 'eventLogged', event: { id: ctx.newId(), text: `AI moved ${action.ref} appointment to ${action.slot}`, at: ctx.now } },
      )
    } else {
      before.push(...requestedUploadChip(action.ref, action.document, action.page))
    }
  }

  return {
    understood: understoodLine(response.understood),
    reply: response.reply,
    chips: [...before, ...response.chips, ...after],
    memory,
    actions,
  }
}

const OFFLINE_REPLIES: Record<ChatFailure, string> = {
  unavailable: "Sorry, I'm having trouble connecting right now. Please try again in a moment.",
  'rate-limited': "You've sent a lot of messages in a short time. Please wait a minute, then try again.",
}

/** What the customer sees when the backend can't answer. Nothing is decided or changed. */
export function offlineTurn(kind: ChatFailure, memory: ChatMemory): Turn {
  return { understood: '', reply: OFFLINE_REPLIES[kind], chips: [], memory, actions: [] }
}
