// Keeps the demo state across page reloads, so a reviewer can switch between
// the customer and staff views without losing what they did.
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

export function loadState(store: KeyValueStore): CaseState {
  try {
    const raw = store.getItem(STORAGE_KEY)
    const parsed: unknown = raw ? JSON.parse(raw) : null
    return looksLikeState(parsed) ? parsed : createInitialState()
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
