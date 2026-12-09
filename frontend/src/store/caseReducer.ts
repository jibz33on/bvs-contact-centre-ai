// The one place where demo state changes. Pure: same input, same output, no mutation.
import { CALL_SCRIPT } from '../lib/call'
import { escalation } from '../lib/triage'
import { clockTime } from '../lib/clock'
import type { ActivityEvent, CaseAction, CaseState, ChatMessage, ChatState, Priority, Ticket } from './types'

/** Bump when CaseState changes shape, so old saved data is ignored. */
export const STATE_VERSION = 7

const PRIORITY_RANK: Record<Priority, number> = { Low: 1, Medium: 2, High: 3 }

const EMPTY_CHAT: ChatState = { messages: [], chips: [], memory: { misunderstood: 0 }, unreadReplies: 0 }

/** The demo starts empty: tickets and documents come from real chats. */
export function createInitialState(): CaseState {
  return {
    version: STATE_VERSION,
    tickets: [],
    applicationChanges: {},
    chat: EMPTY_CHAT,
    documents: [],
    call: { step: 0 },
    events: [],
    seenEvents: 0,
  }
}

function updateTicket(state: CaseState, id: string, change: (ticket: Ticket) => Ticket): CaseState {
  if (!state.tickets.some((t) => t.id === id)) return state
  return { ...state, tickets: state.tickets.map((t) => (t.id === id ? change(t) : t)) }
}

const isChatTicket = (state: CaseState, id: string) => state.chat.memory.ticketId === id

function addToChat(state: CaseState, message: ChatMessage, unread = 0): CaseState {
  const chat = state.chat
  return { ...state, chat: { ...chat, messages: [...chat.messages, message], unreadReplies: chat.unreadReplies + unread } }
}

function sendReply(state: CaseState, action: Extract<CaseAction, { type: 'replySent' }>): CaseState {
  const ticket = state.tickets.find((t) => t.id === action.id)
  if (!ticket) return state
  const onChat = isChatTicket(state, ticket.id)
  const updated = updateTicket(state, ticket.id, (t) => ({
    ...t,
    status: 'Waiting on customer',
    dueAt: null,
    nextAction: 'Respond to the staff reply',
    conversation: onChat ? t.conversation : [...t.conversation, { from: 'agent', text: action.text }],
    timeline: [...t.timeline, { text: `Reply sent by ${t.team}`, at: action.at }],
  }))
  if (!onChat) return updated
  const message: ChatMessage = { id: action.messageId, from: 'agent', author: ticket.team, text: action.text, at: action.at }
  return addToChat(updated, message, 1)
}

function resolve(state: CaseState, action: Extract<CaseAction, { type: 'ticketResolved' }>): CaseState {
  const updated = updateTicket(state, action.id, (t) => ({
    ...t,
    status: 'Resolved',
    dueAt: null,
    nextAction: 'None',
    timeline: [...t.timeline, { text: `Resolved by ${t.team}`, at: action.at }],
  }))
  if (updated === state || !isChatTicket(state, action.id)) return updated
  const text = `Ticket #${action.id} has been resolved. If you still need help, just send a message.`
  return addToChat(updated, { id: action.messageId, from: 'system', text, at: action.at })
}

function decideDocument(state: CaseState, action: Extract<CaseAction, { type: 'documentDecided' }>): CaseState {
  const doc = state.documents.find((d) => d.id === action.id)
  if (!doc) return state
  const documents = state.documents.map((d) => (d.id === action.id ? { ...d, decision: action.decision } : d))
  const updated = { ...state, documents }
  const isThisChat = doc.ref !== undefined && doc.ref === state.chat.memory.ref
  if (!action.chatNote || !isThisChat) return updated
  return addToChat(updated, { id: action.messageId, from: 'system', text: action.chatNote, at: action.at }, 1)
}

/** Applies the overdue rule to every ticket at `now`. Returns the same state when nothing is overdue. */
function checkOverdue(state: CaseState, now: Date): CaseState {
  const results = state.tickets.map((ticket) => ({ ticket, result: escalation(ticket, now) }))
  const escalated = results.filter(({ result }) => result !== null)
  if (escalated.length === 0) return state
  const at = clockTime(now)
  const events: ActivityEvent[] = escalated.map(({ ticket, result }) => ({
    id: `escalated-${ticket.id}-${ticket.dueAt}`,
    text: result!.event,
    at,
    link: `/staff/tickets/${ticket.id}`,
  }))
  return {
    ...state,
    tickets: results.map(({ ticket, result }) => (result ? { ...ticket, ...result.changes, simulated: true } : ticket)),
    events: [...events, ...state.events],
  }
}

/** Demo only: moves every open deadline back by `hours`, as if that much time had passed. */
function skipTime(state: CaseState, hours: number, now: Date): CaseState {
  const shift = (dueAt: string) => new Date(Date.parse(dueAt) - hours * 3_600_000).toISOString()
  const tickets = state.tickets.map((t) => (t.status === 'Open' && t.dueAt ? { ...t, dueAt: shift(t.dueAt), simulated: true } : t))
  return checkOverdue({ ...state, tickets }, now)
}

export function caseReducer(state: CaseState, action: CaseAction): CaseState {
  switch (action.type) {
    case 'reset':
      return createInitialState()

    case 'overdueChecked':
      return checkOverdue(state, new Date(action.now))

    case 'timeSkipped':
      return skipTime(state, action.hours, new Date(action.now))

    case 'eventLogged':
      return { ...state, events: [action.event, ...state.events] }

    case 'eventsSeen':
      return { ...state, seenEvents: state.events.length }

    case 'documentUploaded': {
      const seen = state.newDocuments ?? []
      const newDocuments = seen.includes(action.id) ? seen : [...seen, action.id]
      return { ...state, newDocuments, uploadNotice: action.id }
    }

    case 'uploadNoticeClosed':
      return { ...state, uploadNotice: undefined }

    case 'documentsSeen':
      return { ...state, newDocuments: [] }

    case 'sharedTicketsLoaded': {
      const incoming = new Map(action.tickets.map(ticket => [ticket.id, ticket]))
      const merged = state.tickets.map(ticket => {
        const shared = incoming.get(ticket.id)
        if (!shared) return ticket
        incoming.delete(ticket.id)
        if (ticket.revision && shared.revision && shared.revision <= ticket.revision) return ticket
        if (ticket.simulated && shared.status === 'Open') {
          const serverEvents = new Set(shared.timeline.map(event => `${event.at}:${event.text}`))
          return {
            ...shared, simulated: true,
            priority: PRIORITY_RANK[ticket.priority] >= PRIORITY_RANK[shared.priority] ? ticket.priority : shared.priority,
            dueAt: PRIORITY_RANK[shared.priority] > PRIORITY_RANK[ticket.priority]
              ? (ticket.dueAt && shared.dueAt && Date.parse(ticket.dueAt) < Date.parse(shared.dueAt) ? ticket.dueAt : shared.dueAt)
              : ticket.dueAt,
            escalation: ticket.escalation,
            timeline: [...shared.timeline, ...ticket.timeline.filter(event => !serverEvents.has(`${event.at}:${event.text}`))],
          }
        }
        return shared
      })
      let next = { ...state, tickets: [...incoming.values(), ...merged] }
      const before = state.tickets.find(ticket => ticket.id === state.chat.memory.ticketId)
      const after = next.tickets.find(ticket => ticket.id === state.chat.memory.ticketId)
      if (!before || !after || before === after) return next
      const at = clockTime(after.revision ? new Date(after.revision) : new Date())
      if (before.status !== 'Resolved' && after.status === 'Resolved') {
        next = addToChat(next, {
          id: `resolved-${after.id}-${after.revision}`, from: 'system', at,
          text: `Ticket #${after.id} has been resolved. If you still need help, just send a message.`,
        })
      }
      after.conversation.slice(before.conversation.length).forEach((message, index) => {
        if (message.from === 'agent') next = addToChat(next, {
          id: `reply-${after.id}-${after.revision}-${index}`, from: 'agent', author: after.team, text: message.text, at,
        }, 1)
      })
      return next
    }

    case 'ticketCreated':
      if (state.tickets.some((t) => t.id === action.ticket.id)) return state
      return { ...state, tickets: [action.ticket, ...state.tickets] }

    case 'ticketUpdated':
      return updateTicket(state, action.id, (t) => ({ ...t, ...action.changes }))

    case 'ticketReassigned':
      return updateTicket(state, action.id, (t) => ({
        ...t,
        team: action.team,
        timeline: [...t.timeline, { text: `Reassigned from ${t.team} to ${action.team}`, at: action.at }],
      }))

    case 'ticketResolved':
      return resolve(state, action)

    case 'replySent':
      return sendReply(state, action)

    case 'applicationUpdated': {
      const previous = state.applicationChanges[action.ref] ?? {}
      const applicationChanges = { ...state.applicationChanges, [action.ref]: { ...previous, ...action.changes } }
      return { ...state, applicationChanges }
    }

    case 'chatTurn':
      return {
        ...state,
        chat: {
          ...state.chat,
          messages: [...state.chat.messages, action.customer, action.reply],
          chips: action.chips,
          memory: action.memory,
        },
      }

    case 'chatUpload':
      return {
        ...state,
        chat: {
          ...state.chat,
          messages: [...state.chat.messages, action.customer, action.reply],
          chips: action.chips,
          memory: action.memory,
        },
      }

    case 'documentsReceived': {
      const known = new Set(state.documents.map((d) => d.id))
      const fresh = action.documents.filter((d) => !known.has(d.id))
      return fresh.length ? { ...state, documents: [...fresh, ...state.documents] } : state
    }

    case 'documentDecided':
      return decideDocument(state, action)

    case 'callAdvanced':
      return { ...state, call: { ...state.call, step: Math.min(Math.max(action.step, 0), CALL_SCRIPT.length) } }

    case 'callFinished':
      return state.call.ticketId ? state : { ...state, call: { ...state.call, ticketId: action.ticketId } }

    case 'callRestarted':
      return { ...state, call: { ...state.call, step: 0 } }

    case 'chatOpened':
      return state.chat.unreadReplies === 0 ? state : { ...state, chat: { ...state.chat, unreadReplies: 0 } }
  }
}
