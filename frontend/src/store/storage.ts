// Keeps staff-console data across reloads while starting a fresh customer chat.
import { createInitialState, STATE_VERSION } from './caseReducer'
import type { CaseState } from './types'

export const STORAGE_KEY = 'contact-centre-demo'

/** The part of window.localStorage we use (easy to fake in tests). */
export interface KeyValueStore {
  getItem(key: string): string | null
  setItem(key: string, value: string): void
}

function looksLikeState(value: unknown): value is CaseState {
  if (typeof value !== 'object' || value === null) return false
  const v = value as Partial<CaseState>
  return (
    v.version === STATE_VERSION &&
    Array.isArray(v.tickets) &&
    Array.isArray(v.events) &&
    typeof v.seenEvents === 'number' &&
    typeof v.applicationChanges === 'object' &&
    Array.isArray(v.chat?.messages) &&
    Array.isArray(v.documents) &&
    typeof v.call?.step === 'number'
  )
}

/** Move legacy browser-created numbers out of the shared database namespace. */
function restoreState(state: CaseState): CaseState {
  const renamed = new Map(state.tickets
    .filter(ticket => !ticket.persistent && /^\d+$/.test(ticket.id) && Number(ticket.id) > 1041)
    .map(ticket => [ticket.id, `demo-${ticket.id}`]))
  const localId = (id: string | undefined) => id ? renamed.get(id) ?? id : id
  return {
    ...state,
    chat: createInitialState().chat,
    tickets: state.tickets.map(ticket => renamed.has(ticket.id) ? {
      ...ticket, id: localId(ticket.id)!,
      timeline: ticket.timeline.filter(event => !event.text.startsWith('Acknowledgement email sent')),
    } : ticket),
    call: { ...state.call, ticketId: localId(state.call.ticketId) },
    documents: state.documents.map(document => ({ ...document, ticketId: localId(document.ticketId) })),
    events: state.events.filter(event => {
      const id = event.link?.match(/^\/staff\/tickets\/(\d+)$/)?.[1]
      return !(id && renamed.has(id) && event.text.startsWith('Acknowledgement email sent'))
    }).map(event => {
      const id = event.link?.match(/^\/staff\/tickets\/(\d+)$/)?.[1]
      return id && renamed.has(id) ? { ...event, link: `/staff/tickets/${localId(id)}` } : event
    }),
  }
}

export function loadState(store: KeyValueStore): CaseState {
  try {
    const raw = store.getItem(STORAGE_KEY)
    const parsed: unknown = raw ? JSON.parse(raw) : null
    return looksLikeState(parsed)
      ? restoreState(parsed)
      : createInitialState()
  } catch {
    // Blocked storage or corrupt data: the demo still works, it just starts fresh.
    return createInitialState()
  }
}

export function saveState(store: KeyValueStore, state: CaseState): void {
  try {
    store.setItem(STORAGE_KEY, JSON.stringify(state))
  } catch {
    // Storage full or blocked (e.g. private mode). Nothing to do; state lives in memory.
  }
}
