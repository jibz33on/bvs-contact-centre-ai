import { describe, expect, it } from 'vitest'
import { sampleState } from '../testing/sampleState'
import { caseReducer, createInitialState } from './caseReducer'
import type { ActivityEvent, Ticket } from './types'

const event = (id: string): ActivityEvent => ({ id, text: `Event ${id}`, at: '10:00' })

const newTicket = (): Ticket => ({
  ...sampleState().tickets[0],
  id: '1042',
  subject: 'Delayed visa complaint',
  status: 'Open',
})

describe('createInitialState', () => {
  it('starts empty: no tickets, documents or events, and nothing seen', () => {
    const state = createInitialState()

    expect(state.tickets).toEqual([])
    expect(state.documents).toEqual([])
    expect(state.events).toEqual([])
    expect(state.seenEvents).toBe(0)
  })

  it('sample tickets only use the three ticket teams', () => {
    const teams = new Set(sampleState().tickets.map((t) => t.team))

    expect([...teams].every((team) => ['Visa team', 'Front desk', 'Finance'].includes(team))).toBe(true)
  })
})

describe('caseReducer', () => {
  it('puts the newest event first', () => {
    const once = caseReducer(sampleState(), { type: 'eventLogged', event: event('a') })
    const twice = caseReducer(once, { type: 'eventLogged', event: event('b') })

    expect(twice.events.map((e) => e.id)).toEqual(['b', 'a'])
  })

  it('marks every current event as seen', () => {
    const withEvents = caseReducer(sampleState(), { type: 'eventLogged', event: event('a') })

    const seen = caseReducer(withEvents, { type: 'eventsSeen' })

    expect(seen.seenEvents).toBe(1)
  })

  it('adds a created ticket to the top of the list', () => {
    const state = caseReducer(sampleState(), { type: 'ticketCreated', ticket: newTicket() })

    expect(state.tickets[0].id).toBe('1042')
    expect(state.tickets).toHaveLength(7)
  })

  it('ignores a ticket that already exists, so a double click cannot create two', () => {
    const once = caseReducer(sampleState(), { type: 'ticketCreated', ticket: newTicket() })

    const twice = caseReducer(once, { type: 'ticketCreated', ticket: newTicket() })

    expect(twice).toBe(once)
  })

  it('updates only the named ticket', () => {
    const before = sampleState()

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
    const before = sampleState()

    const after = caseReducer(before, { type: 'ticketUpdated', id: '9999', changes: { status: 'Resolved' } })

    expect(after).toBe(before)
  })

  it('never mutates the previous state', () => {
    const before = sampleState()
    const snapshot = JSON.stringify(before)

    caseReducer(before, { type: 'eventLogged', event: event('a') })
    caseReducer(before, { type: 'ticketCreated', ticket: newTicket() })
    caseReducer(before, { type: 'ticketUpdated', id: '1040', changes: { status: 'Resolved' } })

    expect(JSON.stringify(before)).toBe(snapshot)
  })

  it('reset brings back the starting state', () => {
    const changed = caseReducer(sampleState(), { type: 'ticketCreated', ticket: newTicket() })

    expect(caseReducer(changed, { type: 'reset' })).toEqual(createInitialState())
  })
})

describe('overdue escalation', () => {
  const NOW = new Date('2026-12-05T10:00:00Z')
  const fresh = () => sampleState(NOW)
  const later = (minutes: number) => new Date(NOW.getTime() + minutes * 60_000).toISOString()
  const ticket = (state: ReturnType<typeof fresh>, id: string) => state.tickets.find((t) => t.id === id)!

  it('changes nothing while every deadline is still ahead', () => {
    const before = fresh()

    expect(caseReducer(before, { type: 'overdueChecked', now: later(1) })).toBe(before)
  })

  it('raises an overdue ticket one level and logs it for staff', () => {
    const state = caseReducer(fresh(), { type: 'overdueChecked', now: later(135) })

    expect(ticket(state, '1040')).toMatchObject({ priority: 'High', escalation: 'raised', dueAt: later(255) })
    expect(state.events[0]).toMatchObject({ text: '#1040 escalated: Medium → High', link: '/staff/tickets/1040' })
  })

  it('does the same work only once when checked twice at the same time', () => {
    const once = caseReducer(fresh(), { type: 'overdueChecked', now: later(135) })

    expect(caseReducer(once, { type: 'overdueChecked', now: later(135) })).toBe(once)
  })

  it('simulating 3 hours later moves open deadlines back and escalates what is now overdue', () => {
    const state = caseReducer(fresh(), { type: 'timeSkipped', hours: 3, now: NOW.toISOString() })

    expect(ticket(state, '1040')).toMatchObject({ priority: 'High', escalation: 'raised' })
    expect(ticket(state, '1040').timeline.at(-1)?.text).toBe('Escalated automatically: overdue by 50 m · Medium → High')
  })

  it('a second simulated 3 hours sends the same ticket to the supervisor', () => {
    const once = caseReducer(fresh(), { type: 'timeSkipped', hours: 3, now: NOW.toISOString() })

    const twice = caseReducer(once, { type: 'timeSkipped', hours: 3, now: NOW.toISOString() })

    expect(ticket(twice, '1040')).toMatchObject({ priority: 'High', escalation: 'supervisor' })
    expect(twice.events[0].text).toBe('#1040 escalated to supervisor')
  })

  it('stops the clock once staff have replied', () => {
    const replied = caseReducer(fresh(), { type: 'replySent', id: '1040', text: 'Hi', at: '10:05', messageId: 'm1' })

    expect(ticket(replied, '1040').dueAt).toBeNull()
    const skipped = caseReducer(replied, { type: 'timeSkipped', hours: 9, now: NOW.toISOString() })
    expect(ticket(skipped, '1040')).toEqual(ticket(replied, '1040'))
  })
})

it('reloads shared tickets after reset', () => {
  const initial = sampleState()
  const shared = { ...initial.tickets[0], id: '9001', persistent: true, revision: '2026-12-05T10:00:00+00:00' }
  const loaded = caseReducer(initial, { type: 'sharedTicketsLoaded', tickets: [shared] })
  const reset = caseReducer(loaded, { type: 'reset' })
  const reloaded = caseReducer(reset, { type: 'sharedTicketsLoaded', tickets: [shared] })
  expect(reloaded.tickets.map(ticket => ticket.id)).toContain('9001')
  expect(reloaded.tickets).toHaveLength(1)
})

it('keeps simulated deadlines locally while accepting new shared history', () => {
  const initial = sampleState()
  const now = new Date()
  const shared = {
    ...initial.tickets[0], id: '9001', persistent: true,
    revision: '2026-12-05T10:00:00+00:00',
    status: 'Open' as const, priority: 'Medium' as const,
    dueAt: new Date(now.getTime() + 3600_000).toISOString(),
  }
  const loaded = caseReducer(initial, { type: 'sharedTicketsLoaded', tickets: [shared] })
  const simulated = caseReducer(loaded, { type: 'timeSkipped', hours: 3, now: now.toISOString() })
  const changed = simulated.tickets.find(ticket => ticket.id === '9001')!
  const update = { ...shared, revision: '2026-12-05T10:01:00+00:00', timeline: [{ text: 'Acknowledgement email sent to j•••@gmail.com', at: '10:01' }] }
  const refreshed = caseReducer(simulated, { type: 'sharedTicketsLoaded', tickets: [update] })
  expect(refreshed.tickets.find(ticket => ticket.id === '9001')).toMatchObject({ dueAt: changed.dueAt, priority: changed.priority })
  expect(refreshed.tickets.find(ticket => ticket.id === '9001')!.timeline).toContainEqual(update.timeline[0])
  const stale = caseReducer(refreshed, { type: 'sharedTicketsLoaded', tickets: [shared] })
  expect(stale.tickets.find(ticket => ticket.id === '9001')!.revision).toBe(update.revision)
})

it('accepts a real higher priority over a browser simulation and rejects stale staff responses', () => {
  const initial = sampleState()
  const shared = { ...initial.tickets[0], id: '9001', persistent: true,
    revision: '2026-12-05T10:00:00+00:00', status: 'Open' as const, priority: 'Low' as const,
    dueAt: new Date(Date.now() + 3600_000).toISOString(), conversation: [],
  }
  const loaded = caseReducer(initial, { type: 'sharedTicketsLoaded', tickets: [shared] })
  const simulated = caseReducer(loaded, { type: 'timeSkipped', hours: 3, now: new Date().toISOString() })
  const newer = { ...shared, team: 'Finance' as const, priority: 'High' as const, revision: '2026-12-05T10:02:00+00:00' }
  const fresh = caseReducer(simulated, { type: 'sharedTicketsLoaded', tickets: [newer] })
  const stale = { ...shared, status: 'Resolved' as const, revision: '2026-12-05T10:01:00+00:00' }
  const after = caseReducer(fresh, { type: 'sharedTicketsLoaded', tickets: [stale] })
  expect(after.tickets.find(ticket => ticket.id === '9001')).toMatchObject({ team: 'Finance', priority: 'High', status: 'Open' })
})

it('delivers a persisted staff reply to the current chat once', () => {
  const initial = sampleState()
  const shared = { ...initial.tickets[0], id: '9001', persistent: true, conversation: [], revision: '2026-12-05T10:00:00+00:00' }
  const loaded = caseReducer(initial, { type: 'sharedTicketsLoaded', tickets: [shared] })
  const current = { ...loaded, chat: { ...loaded.chat, memory: { misunderstood: 0, ticketId: '9001' } } }
  const replied = { ...shared, revision: '2026-12-05T10:01:00+00:00', conversation: [{ from: 'agent' as const, text: 'We are reviewing this.' }] }
  const first = caseReducer(current, { type: 'sharedTicketsLoaded', tickets: [replied] })
  const again = caseReducer(first, { type: 'sharedTicketsLoaded', tickets: [replied] })
  expect(again.chat.messages.filter(message => message.from === 'agent')).toHaveLength(1)
  expect(again.chat.unreadReplies).toBe(1)
})

describe('uploaded documents', () => {
  it('remembers a new upload for the staff badge and the pop-up', () => {
    const state = caseReducer(createInitialState(), { type: 'documentUploaded', id: 'd1' })
    expect(state.newDocuments).toEqual(['d1'])
    expect(state.uploadNotice).toBe('d1')
  })

  it('counts each upload once', () => {
    let state = caseReducer(createInitialState(), { type: 'documentUploaded', id: 'd1' })
    state = caseReducer(state, { type: 'documentUploaded', id: 'd2' })
    state = caseReducer(state, { type: 'documentUploaded', id: 'd1' })
    expect(state.newDocuments).toEqual(['d1', 'd2'])
    expect(state.uploadNotice).toBe('d1')
  })

  it('closes the pop-up without clearing the badge', () => {
    let state = caseReducer(createInitialState(), { type: 'documentUploaded', id: 'd1' })
    state = caseReducer(state, { type: 'uploadNoticeClosed' })
    expect(state.uploadNotice).toBeUndefined()
    expect(state.newDocuments).toEqual(['d1'])
  })

  it('clears the badge once staff open Documents', () => {
    let state = caseReducer(createInitialState(), { type: 'documentUploaded', id: 'd1' })
    state = caseReducer(state, { type: 'documentsSeen' })
    expect(state.newDocuments).toEqual([])
  })
})
