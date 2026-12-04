// The one place where demo state changes. Pure: same input, same output, no mutation.
import { SEED_DOCUMENTS } from '../data/documents'
import { SEED_TICKETS } from '../data/tickets'
import { CALL_SCRIPT } from '../lib/call'
import type { CaseAction, CaseState, ChatMessage, ChatState, Ticket } from './types'

/** Bump when CaseState changes shape, so old saved data is ignored. */
export const STATE_VERSION = 4

const EMPTY_CHAT: ChatState = { messages: [], chips: [], memory: { misunderstood: 0 }, unreadReplies: 0 }

export function createInitialState(): CaseState {
  return {
    version: STATE_VERSION,
    tickets: [...SEED_TICKETS],
    applicationChanges: {},
    chat: EMPTY_CHAT,
    documents: [...SEED_DOCUMENTS],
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
    due: 'Replied in time',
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
    due: '—',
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

export function caseReducer(state: CaseState, action: CaseAction): CaseState {
  switch (action.type) {
    case 'reset':
      return createInitialState()

    case 'eventLogged':
      return { ...state, events: [action.event, ...state.events] }

    case 'eventsSeen':
      return { ...state, seenEvents: state.events.length }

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
        chat: { ...state.chat, messages: [...state.chat.messages, action.customer, action.reply], chips: action.chips },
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
