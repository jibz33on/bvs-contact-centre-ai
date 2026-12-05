import { describe, expect, it } from 'vitest'
import { APPLICATIONS } from '../data/applications'
import { SEED_TICKETS } from '../data/tickets'
import type { CaseAction, ChatMemory, Ticket } from '../store/types'
import { receiveUploads } from './uploads'

const TODAY = new Date('2026-12-03')
const AISHA: ChatMemory = { name: 'Aisha Khan', ref: 'BVS-10234', misunderstood: 0, ticketId: 'demo-1042' }
const AISHA_NO_TICKET: ChatMemory = { name: 'Aisha Khan', ref: 'BVS-10234', misunderstood: 0 }
const TICKET_1042: Ticket = { ...SEED_TICKETS[0], id: 'demo-1042', customer: 'Aisha Khan', ref: 'BVS-10234', team: 'Visa team', status: 'Open' }

function upload(ids: string[], memory: ChatMemory = AISHA) {
  let n = 0
  return receiveUploads({
    sampleIds: ids,
    memory,
    applications: APPLICATIONS,
    tickets: [TICKET_1042, ...SEED_TICKETS],
    now: '10:20',
    today: TODAY,
    newId: () => `id-${++n}`,
  })
}

const ofType = <T extends CaseAction['type']>(actions: CaseAction[], type: T) =>
  actions.filter((a): a is Extract<CaseAction, { type: T }> => a.type === type)

describe('receiveUploads', () => {
  it("stores Aisha's passport on her case and ticket", () => {
    const [received] = ofType(upload(['aisha-passport']).actions, 'documentsReceived')

    expect(received.documents[0]).toMatchObject({
      sampleId: 'aisha-passport',
      customer: 'Aisha Khan',
      ref: 'BVS-10234',
      ticketId: 'demo-1042',
      source: 'Chat',
    })
  })

  it('clears the passport blocker so the chat stops asking for it', () => {
    const [update] = ofType(upload(['aisha-passport']).actions, 'applicationUpdated')

    expect(update).toEqual({
      type: 'applicationUpdated',
      ref: 'BVS-10234',
      changes: { blocker: null, status: 'In review · passport received' },
    })
  })

  it('moves ticket #demo-1042 on to "check the passport, then reply" with a new draft', () => {
    const [update] = ofType(upload(['aisha-passport']).actions, 'ticketUpdated')

    expect(update.id).toBe('demo-1042')
    expect(update.changes.nextAction).toBe('Check the passport, then reply')
    expect(update.changes.replyBody?.join(' ')).toMatch(/passed our checks/)
    expect(update.changes.timeline?.at(-1)).toEqual({ text: 'Passport received in chat · checks passed', at: '10:20' })
  })

  it('tells her it passed and that the team knows', () => {
    const { reply } = upload(['aisha-passport'])

    expect(reply).toContain('**Passport** · Checks passed')
    expect(reply).toContain('✓ MRZ check digits valid')
    expect(reply).toMatch(/back in review/)
    expect(reply).toContain('#demo-1042')
  })

  it('refuses an expired passport and keeps the blocker', () => {
    const result = upload(['aisha-old-passport'])

    expect(result.reply).toContain('✕ Expired on 11 Jun 2024')
    expect(result.reply).toMatch(/valid for at least 6 months/)
    expect(ofType(result.actions, 'applicationUpdated')).toEqual([])
    expect(result.chips.some((c) => c.upload?.includes('aisha-passport'))).toBe(true)
  })

  it('checks all three documents against each other', () => {
    const { reply, actions } = upload(['aisha-passport', 'aisha-visa', 'aisha-eid'])

    expect(ofType(actions, 'documentsReceived')[0].documents).toHaveLength(3)
    expect(reply).toContain('✓ Visa belongs to this passport (U12345678)')
  })

  it('reminds her the passport is still needed when she only sends a visa', () => {
    expect(upload(['aisha-visa']).reply).toMatch(/still need your \*\*passport copy\*\*/)
  })

  it('logs one staff event per document, linked to that document', () => {
    const events = ofType(upload(['aisha-passport', 'aisha-visa']).actions, 'eventLogged')

    expect(events.map((e) => e.event.link)).toEqual(['/staff/documents/id-1', '/staff/documents/id-2'])
  })

  it('opens a Front desk ticket when a document fails its checks and there is no ticket yet', () => {
    const result = upload(['aisha-old-passport'], AISHA_NO_TICKET)

    const [created] = ofType(result.actions, 'ticketCreated')
    expect(created.ticket).toMatchObject({ id: 'demo-1043', team: 'Front desk', priority: 'Medium', ref: 'BVS-10234' })
    expect(created.ticket.rule).toBe('Document check failed → Front desk, Medium')
    expect(result.memory.ticketId).toBe('demo-1043')
    expect(ofType(result.actions, 'documentsReceived')[0].documents[0].ticketId).toBe('demo-1043')
    expect(result.reply).toMatch(/ticket \*\*#demo-1043\*\*/)
  })

  it('adds a failed check to the existing ticket instead of opening another', () => {
    const result = upload(['aisha-old-passport'])

    expect(ofType(result.actions, 'ticketCreated')).toEqual([])
    const [update] = ofType(result.actions, 'ticketUpdated')
    expect(update.id).toBe('demo-1042')
    expect(update.changes.timeline?.at(-1)?.text).toMatch(/^Document check failed: Passport/)
    expect(result.memory.ticketId).toBe('demo-1042')
  })

  it('never links the customer to the staff console', () => {
    expect(upload(['aisha-passport']).chips.some((c) => c.to?.startsWith('/staff'))).toBe(false)
  })

  it('opens no ticket when every document passes', () => {
    expect(ofType(upload(['aisha-passport'], AISHA_NO_TICKET).actions, 'ticketCreated')).toEqual([])
  })
})
