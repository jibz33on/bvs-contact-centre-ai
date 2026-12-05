import type { CaseState } from './types'
import { describe, expect, it } from 'vitest'
import { createInitialState } from './caseReducer'
import { loadState, saveState, STORAGE_KEY, type KeyValueStore } from './storage'

function memoryStore(initial: Record<string, string> = {}): KeyValueStore {
  const data = new Map(Object.entries(initial))
  return {
    getItem: (key) => data.get(key) ?? null,
    setItem: (key, value) => void data.set(key, value),
  }
}

describe('storage', () => {
  it('round-trips a saved state', () => {
    const store = memoryStore()
    const state = { ...createInitialState(), seenEvents: 3 }

    saveState(store, state)

    expect(loadState(store)).toEqual(state)
  })

  it('clears saved chat while preserving staff-console data', () => {
    const store = memoryStore()
    const initial = createInitialState()
    const saved: CaseState = {
      ...initial,
      tickets: [{ ...initial.tickets[0], subject: 'Saved customer enquiry' }],
      documents: initial.documents.slice(0, 1),
      events: [{ id: 'saved-event', text: 'Enquiry opened', at: '2026-12-04' }],
      seenEvents: 1,
      applicationChanges: { 'BVS-10234': { status: 'In review' } },
      call: { step: 2, ticketId: 'saved-ticket' },
      chat: {
        messages: [{ id: 'saved-message', from: 'customer', text: 'hello', at: '2026-12-04' }],
        chips: [{ label: 'Check status', say: 'check status' }],
        unreadReplies: 2,
        memory: { sessionId: 'old-session', name: 'Aisha Khan', pending: 'status', misunderstood: 1 },
      },
    }

    saveState(store, saved)

    expect(loadState(store)).toEqual({ ...saved, chat: initial.chat })
    expect(saved.chat.memory.sessionId).toBe('old-session')
  })

  it('starts fresh when nothing is saved', () => {
    expect(loadState(memoryStore())).toEqual(createInitialState())
  })

  it('starts fresh when the saved data is not valid JSON', () => {
    expect(loadState(memoryStore({ [STORAGE_KEY]: '{oops' }))).toEqual(createInitialState())
  })

  it('starts fresh when the saved data is from another version', () => {
    const old = JSON.stringify({ ...createInitialState(), version: -1 })

    expect(loadState(memoryStore({ [STORAGE_KEY]: old }))).toEqual(createInitialState())
  })

  it('starts fresh when the saved data has the wrong shape', () => {
    const broken = JSON.stringify({ version: createInitialState().version, tickets: 'x' })

    expect(loadState(memoryStore({ [STORAGE_KEY]: broken }))).toEqual(createInitialState())
  })

  it('still works when the browser blocks storage', () => {
    const blocked: KeyValueStore = {
      getItem: () => {
        throw new Error('blocked')
      },
      setItem: () => {
        throw new Error('blocked')
      },
    }

    expect(loadState(blocked)).toEqual(createInitialState())
    expect(() => saveState(blocked, createInitialState())).not.toThrow()
  })
})

it('migrates legacy browser ticket numbers and removes unconfirmed email claims', () => {
  const store = memoryStore()
  const initial = createInitialState()
  const legacy = {
    ...initial,
    tickets: [{ ...initial.tickets[0], id: '1042', timeline: [{ text: 'Acknowledgement email sent to j•••@example.com', at: '10:00' }] }],
    call: { step: 3, ticketId: '1042' },
  }
  saveState(store, legacy)
  const loaded = loadState(store)
  expect(loaded.tickets[0].id).toBe('demo-1042')
  expect(loaded.tickets[0].timeline).toEqual([])
  expect(loaded.call).toEqual({ step: 3, ticketId: 'demo-1042' })
})
