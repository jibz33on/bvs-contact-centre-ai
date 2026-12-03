import { describe, expect, it } from 'vitest'
import { caseReducer, createInitialState } from './caseReducer'
import type { ActivityEvent, Ticket } from './types'

const event = (id: string): ActivityEvent => ({ id, text: `Event ${id}`, at: '10:00' })

const newTicket = (): Ticket => ({
  ...createInitialState().tickets[0],
  id: '1042',
  subject: 'Delayed visa complaint',
  status: 'Open',
})

describe('createInitialState', () => {
  it('starts with the seed tickets, no events and nothing seen', () => {
    const state = createInitialState()

    expect(state.tickets.map((t) => t.id)).toEqual(['1041', '1040', '1039', '1038', '1037', '1036'])
    expect(state.events).toEqual([])
    expect(state.seenEvents).toBe(0)
  })
})

describe('caseReducer', () => {
  it('puts the newest event first', () => {
    const once = caseReducer(createInitialState(), { type: 'eventLogged', event: event('a') })
    const twice = caseReducer(once, { type: 'eventLogged', event: event('b') })

    expect(twice.events.map((e) => e.id)).toEqual(['b', 'a'])
  })

  it('marks every current event as seen', () => {
    const withEvents = caseReducer(createInitialState(), { type: 'eventLogged', event: event('a') })

    const seen = caseReducer(withEvents, { type: 'eventsSeen' })

    expect(seen.seenEvents).toBe(1)
  })

  it('adds a created ticket to the top of the list', () => {
    const state = caseReducer(createInitialState(), { type: 'ticketCreated', ticket: newTicket() })

    expect(state.tickets[0].id).toBe('1042')
    expect(state.tickets).toHaveLength(7)
  })

  it('ignores a ticket that already exists, so a double click cannot create two', () => {
    const once = caseReducer(createInitialState(), { type: 'ticketCreated', ticket: newTicket() })

    const twice = caseReducer(once, { type: 'ticketCreated', ticket: newTicket() })

    expect(twice).toBe(once)
  })

  it('updates only the named ticket', () => {
    const before = createInitialState()

    const after = caseReducer(before, {
      type: 'ticketUpdated',
      id: '1040',
      changes: { status: 'Waiting on customer', team: 'Visa team' },
    })

    const updated = after.tickets.find((t) => t.id === '1040')
    expect(updated?.status).toBe('Waiting on customer')
    expect(updated?.team).toBe('Visa team')
    expect(after.tickets.find((t) => t.id === '1041')).toBe(before.tickets.find((t) => t.id === '1041'))
  })

  it('leaves state unchanged when updating an unknown ticket', () => {
    const before = createInitialState()

    const after = caseReducer(before, { type: 'ticketUpdated', id: '9999', changes: { status: 'Resolved' } })

    expect(after).toBe(before)
  })

  it('never mutates the previous state', () => {
    const before = createInitialState()
    const snapshot = JSON.stringify(before)

    caseReducer(before, { type: 'eventLogged', event: event('a') })
    caseReducer(before, { type: 'ticketCreated', ticket: newTicket() })
    caseReducer(before, { type: 'ticketUpdated', id: '1040', changes: { status: 'Resolved' } })

    expect(JSON.stringify(before)).toBe(snapshot)
  })

  it('reset brings back the starting state', () => {
    const changed = caseReducer(createInitialState(), { type: 'ticketCreated', ticket: newTicket() })

    expect(caseReducer(changed, { type: 'reset' })).toEqual(createInitialState())
  })
})
