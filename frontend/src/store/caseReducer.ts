// The one place where demo state changes. Pure: same input, same output, no mutation.
import { SEED_TICKETS } from '../data/tickets'
import type { CaseAction, CaseState } from './types'

/** Bump when CaseState changes shape, so old saved data is ignored. */
export const STATE_VERSION = 1

export function createInitialState(): CaseState {
  return {
    version: STATE_VERSION,
    tickets: [...SEED_TICKETS],
    events: [],
    seenEvents: 0,
  }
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

    case 'ticketUpdated': {
      if (!state.tickets.some((t) => t.id === action.id)) return state
      const tickets = state.tickets.map((t) => (t.id === action.id ? { ...t, ...action.changes } : t))
      return { ...state, tickets }
    }
  }
}
