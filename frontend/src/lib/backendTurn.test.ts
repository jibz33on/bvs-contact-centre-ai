import { describe, expect, it } from 'vitest'
import { APPLICATIONS } from '../data/applications'
import type { ChatMemory, Ticket } from '../store/types'
import { backendTurn, offlineTurn } from './backendTurn'
import type { ChatReply } from './chatApi'

let ids = 0
const newId = () => `id-${++ids}`

function reply(overrides: Partial<ChatReply> = {}): ChatReply {
  return {
    sessionId: 'session-1',
    reply: 'Thanks, Aisha. Your residence visa (**BVS-10234**) is **in review**.',
    understood: { intent: 'status', label: 'Application status', ref: 'BVS-10234', urgent: false, frustrated: false },
    memory: { name: 'Aisha Khan', ref: 'BVS-10234', pending: null, offeredSlots: [] },
    chips: [{ label: 'This is taking too long', say: 'This is taking too long, it has been 2 weeks!' }],
    actions: [],
    meta: { source: 'nova', understoodBy: 'nova', modelId: 'amazon.nova-pro-v1:0', fallback: false, latencyMs: 700, newSession: true },
    ...overrides,
  }
}

const ESCALATE = {
  type: 'escalate' as const,
  ticketNumber: '5042',
  reason: 'complaint' as const,
  category: 'Complaint',
  priority: 'High' as const,
  team: 'Visa team' as const,
  rule: 'Open more than 10 days → High',
  why: 'Customer is unhappy about a 14-day delay.',
  nextAction: 'Chase the missing passport copy',
}

const base = { text: 'Aisha Khan, BVS-10234', memory: { misunderstood: 0 } as ChatMemory, applications: APPLICATIONS, tickets: [] as Ticket[], now: '10:00', newId }

describe('backendTurn', () => {
  it("shows the backend's reply and chips and remembers the session and identity", () => {
    const turn = backendTurn({ ...base, response: reply() })

    expect(turn.reply).toContain('**BVS-10234**')
    expect(turn.chips.map((c) => c.label)).toContain('This is taking too long')
    expect(turn.memory).toMatchObject({ sessionId: 'session-1', name: 'Aisha Khan', ref: 'BVS-10234', misunderstood: 0 })
    expect(turn.understood).toBe('Application status')
    expect(turn.actions).toEqual([])
  })

  it('adds mood flags to the understood line', () => {
    const turn = backendTurn({
      ...base,
      response: reply({ understood: { intent: 'complaint', label: 'Complaint', ref: null, urgent: true, frustrated: true } }),
    })

    expect(turn.understood).toBe('Complaint · frustrated · urgent')
  })

  it("creates one ticket from an escalate action using the backend's team, priority and rule", () => {
    const turn = backendTurn({ ...base, response: reply({ actions: [ESCALATE] }) })

    const created = turn.actions.find((a) => a.type === 'ticketCreated')
    expect(created?.type === 'ticketCreated' && created.ticket).toMatchObject({
      id: '5042',
      persistent: true,
      team: 'Visa team',
      priority: 'High',
      rule: 'Open more than 10 days → High',
      nextAction: 'Chase the missing passport copy',
      customer: 'Aisha Khan',
      ref: 'BVS-10234',
      channel: 'Chat',
    })
    const id = created?.type === 'ticketCreated' ? created.ticket.id : ''
    expect(turn.memory.ticketId).toBe(id)
    expect(turn.chips.some((c) => c.to?.startsWith('/staff'))).toBe(false)
  })

  it('creates a Front desk ticket for a new enquiry', () => {
    const enquiry = { ...ESCALATE, reason: 'new-enquiry' as const, team: 'Front desk' as const, priority: 'Low' as const }

    const turn = backendTurn({ ...base, memory: { misunderstood: 0 }, response: reply({ actions: [enquiry], memory: { name: null, ref: null, pending: null, offeredSlots: [] } }) })

    const created = turn.actions.find((a) => a.type === 'ticketCreated')
    expect(created?.type === 'ticketCreated' && created.ticket).toMatchObject({ team: 'Front desk', customer: 'Website visitor' })
  })

  it('creates a Front desk lookup ticket with the email for an enquiry without a reference', () => {
    const lookup = {
      ...ESCALATE,
      reason: 'case-lookup' as const,
      team: 'Front desk' as const,
      priority: 'Medium' as const,
      contactEmail: 'jibin@example.com',
    }

    const turn = backendTurn({
      ...base,
      memory: { misunderstood: 0 },
      response: reply({ actions: [lookup], memory: { name: 'Jibin Kunjumon', ref: null, pending: 'status', offeredSlots: [] } }),
    })

    const created = turn.actions.find((a) => a.type === 'ticketCreated')
    expect(created?.type === 'ticketCreated' && created.ticket).toMatchObject({
      team: 'Front desk',
      customer: 'Jibin Kunjumon',
      subject: 'Find an application (no reference)',
      contactEmail: 'j•••@example.com',
    })
    const logged = turn.actions.filter((a) => a.type === 'eventLogged').map((a) => JSON.stringify(a))
    expect(logged.join(' ')).not.toContain('jibin@example.com')
  })

  it('updates the appointment locally when the backend books a slot', () => {
    const booked = { type: 'appointmentBooked' as const, ref: 'BVS-10198', slot: 'Fri 11 Dec, 09:00' }

    const turn = backendTurn({ ...base, response: reply({ actions: [booked] }) })

    expect(turn.actions).toContainEqual({ type: 'applicationUpdated', ref: 'BVS-10198', changes: { appointment: 'Fri 11 Dec, 09:00' } })
  })

  it('offers a real upload button for the document the backend asks for', () => {
    const request = { type: 'requestUpload' as const, ref: 'BVS-10102', document: 'passport' as const }

    const turn = backendTurn({ ...base, response: reply({ actions: [request] }) })

    expect(turn.chips[0]).toEqual({ label: 'Upload passport', uploadDocument: 'passport' })
    expect(turn.chips.some((chip) => chip.upload)).toBe(false)
  })

  it('labels the button for a passport back page and offers no sample', () => {
    const request = { type: 'requestUpload' as const, ref: 'BVS-10234', document: 'passport' as const, page: 'back' as const }

    const turn = backendTurn({ ...base, response: reply({ actions: [request] }) })

    expect(turn.chips[0]).toEqual({ label: 'Add back page', uploadDocument: 'passport' })
    expect(turn.chips.some((chip) => chip.upload)).toBe(false)
  })

  it('keeps a sample document as a demo backup when one exists', () => {
    const request = { type: 'requestUpload' as const, ref: 'BVS-10234', document: 'emirates-id' as const }

    const turn = backendTurn({ ...base, response: reply({ actions: [request] }) })

    expect(turn.chips[0]).toEqual({ label: 'Upload Emirates ID', uploadDocument: 'emirates-id' })
    expect(turn.chips[1]).toEqual({ label: 'Use a sample Emirates ID', upload: ['aisha-eid'] })
  })

  it('records a ticket when uploads failed three times', () => {
    const escalate = {
      type: 'escalate' as const,
      ticketNumber: '1050',
      reason: 'upload-failed' as const,
      category: 'Document upload',
      priority: 'Medium' as const,
      team: 'Front desk' as const,
      rule: '3 failed uploads → Front desk, Medium',
      why: "Customer couldn't upload their passport after 3 tries (wrong type).",
      nextAction: 'Help the customer send the document',
    }

    const turn = backendTurn({ ...base, response: reply({ actions: [escalate] }) })

    expect(turn.memory.ticketId).toBe('1050')
  })

  it('records a passport check ticket with its own subject and team', () => {
    const escalate = {
      type: 'escalate' as const,
      ticketNumber: '1051',
      reason: 'document-check' as const,
      category: 'Document check',
      priority: 'High' as const,
      team: 'Visa team' as const,
      rule: 'Passport name differs from the case → Visa team, High',
      why: "The name on the uploaded passport doesn't match the application.",
      nextAction: 'Check the passport against the application',
    }

    const turn = backendTurn({ ...base, response: reply({ actions: [escalate] }) })

    expect(turn.memory.ticketId).toBe('1051')
    const created = turn.actions.find((a) => a.type === 'ticketCreated')
    expect(created && 'ticket' in created && created.ticket.subject).toMatch(/^Passport needs a person to check/)
    expect(created && 'ticket' in created && created.ticket.team).toBe('Visa team')
  })

  it('keeps offered slots so a tapped slot can be recognised', () => {
    const turn = backendTurn({
      ...base,
      response: reply({ memory: { name: 'Rahul Menon', ref: 'BVS-10198', pending: null, offeredSlots: ['Thu 10 Dec, 11:30'] } }),
    })

    expect(turn.memory.offeredSlots).toEqual(['Thu 10 Dec, 11:30'])
  })
})

describe('offlineTurn', () => {
  it('apologises and keeps the memory when the server cannot be reached', () => {
    const memory: ChatMemory = { misunderstood: 0, sessionId: 'session-1', name: 'Aisha Khan' }

    const turn = offlineTurn('unavailable', memory)

    expect(turn.reply).toMatch(/trouble connecting/)
    expect(turn.memory).toBe(memory)
    expect(turn.actions).toEqual([])
  })

  it('asks the customer to slow down when rate limited', () => {
    expect(offlineTurn('rate-limited', { misunderstood: 0 }).reply).toMatch(/a lot of messages/)
  })
})

it('keeps the existing ticket without creating another, and never links the customer to the staff console', () => {
  const first = backendTurn({ ...base, response: reply({ actions: [ESCALATE] }) })
  const created = first.actions.find(a => a.type === 'ticketCreated')
  if (!created || created.type !== 'ticketCreated') throw new Error('Missing ticket')
  const next = backendTurn({ ...base, memory: first.memory, tickets: [created.ticket], response: reply({ meta: { ...reply().meta, newSession: false } }) })
  expect(next.memory.ticketId).toBe(created.ticket.id)
  expect(next.chips.some(c => c.to?.startsWith('/staff'))).toBe(false)
  expect(next.actions).toEqual([])
})

it('puts an email the customer gives after the ticket onto that ticket, masked in the timeline', () => {
  const human = { ...ESCALATE, reason: 'human' as const, team: 'Front desk' as const, priority: 'Medium' as const }
  const anonymous = { misunderstood: 0 } as ChatMemory
  const anonymousReply = { name: null, ref: null, pending: null, offeredSlots: [] }
  const first = backendTurn({ ...base, memory: anonymous, response: reply({ memory: anonymousReply, actions: [human] }) })
  const created = first.actions.find(a => a.type === 'ticketCreated')
  if (!created || created.type !== 'ticketCreated') throw new Error('Missing ticket')

  const next = backendTurn({
    ...base,
    memory: first.memory,
    tickets: [created.ticket],
    response: reply({ memory: anonymousReply, actions: [{ type: 'contactEmail', email: 'sam.lee@example.com' }], meta: { ...reply().meta, newSession: false } }),
  })

  const updated = next.actions.find(a => a.type === 'ticketUpdated')
  if (!updated || updated.type !== 'ticketUpdated') throw new Error('Missing update')
  expect(updated.id).toBe(created.ticket.id)
  expect(updated.changes.contactEmail).toBe('s•••@example.com')
  expect(updated.changes.timeline?.at(-1)?.text).toBe('Contact email provided')
})

it('clears an old ticket when the backend starts a new session', () => {
  const next = backendTurn({ ...base, memory: { ...base.memory, ticketId: 'old', sessionId: 'expired' }, response: reply() })
  expect(next.memory.ticketId).toBeUndefined()
})

it('leaves email delivery history to the backend', () => {
  const turn = backendTurn({ ...base, response: reply({ actions: [ESCALATE] }) })
  const created = turn.actions.find(a => a.type === 'ticketCreated')
  if (!created || created.type !== 'ticketCreated') throw new Error('Missing ticket')
  const acknowledgement = created.ticket.timeline.find(event => /email sent/i.test(event.text))
  expect(acknowledgement).toBeUndefined()
})


it('does not invent a ticket number when persistence failed', () => {
  const turn = backendTurn({ ...base, response: reply({ actions: [{ ...ESCALATE, ticketNumber: null }] }) })
  expect(turn.actions.some(action => action.type === 'ticketCreated')).toBe(false)
  expect(turn.memory.ticketId).toBeUndefined()
})
