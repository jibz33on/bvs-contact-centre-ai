// The customer ↔ staff loop through the store: whatever one side promises,
// the other side sees on the same case.
import { sampleState } from '../testing/sampleState'
import { describe, expect, it } from 'vitest'
import { respond } from '../lib/assistant'
import { maskEmail } from '../lib/chatTickets'
import { caseReducer } from './caseReducer'
import { allApplications, conversationFor, findTicket, nextOwner } from './selectors'
import type { CaseState } from './types'

let ids = 0
const newId = () => `id-${++ids}`

/** Sends a customer message the same way the chat UI does. */
function send(state: CaseState, text: string): CaseState {
  const turn = respond({
    text,
    memory: state.chat.memory,
    applications: allApplications(state),
    tickets: state.tickets,
    now: '10:00',
    newId,
  })
  const withTurn = caseReducer(state, {
    type: 'chatTurn',
    customer: { id: newId(), from: 'customer', text, at: '10:00', understood: turn.understood },
    reply: { id: newId(), from: 'ai', text: turn.reply, at: '10:00' },
    chips: turn.chips,
    memory: turn.memory,
  })
  return turn.actions.reduce(caseReducer, withTurn)
}

const aisha = () => send(sampleState(), 'Aisha Khan, BVS-10234. My visa is 2 weeks late, this is unacceptable!')

describe('customer to staff', () => {
  it('shows the live chat as the conversation on the new ticket', () => {
    const state = aisha()
    const ticket = findTicket(state, 'demo-1042')!.ticket

    expect(conversationFor(state, ticket).map((m) => m.from)).toEqual(['customer', 'ai'])
  })

  it('makes staff the owner of the next action', () => {
    const state = aisha()

    expect(nextOwner(findTicket(state, 'demo-1042')!.ticket)).toBe('Visa team')
  })

  it('keeps a moved appointment on the application', () => {
    let state = send(sampleState(), 'Can I reschedule my appointment? My reference is BVS-10198')
    state = send(state, 'Fri 11 Dec, 09:00')

    expect(allApplications(state)['BVS-10198'].appointment).toBe('Fri 11 Dec, 09:00')
  })
})

describe('acknowledgement', () => {
  it('records chat acknowledgement without claiming email delivery', () => {
    const ticket = findTicket(aisha(), 'demo-1042')!.ticket

    expect(ticket.timeline.map((t) => t.text)).toContain('Acknowledgement shown in the chat')
  })

  it('keeps the email address out of the activity log', () => {
    const state = aisha()

    expect(state.events.map((e) => e.text)).toContain('Acknowledgement shown in the chat')
    expect(state.events.some((e) => e.text.includes('@'))).toBe(false)
  })

  it('gives the new ticket a real deadline from its priority', () => {
    const ticket = findTicket(aisha(), 'demo-1042')!.ticket
    const hoursLeft = (Date.parse(ticket.dueAt!) - Date.now()) / 3_600_000

    expect(ticket.priority).toBe('High')
    expect(hoursLeft).toBeGreaterThan(1.9)
    expect(hoursLeft).toBeLessThanOrEqual(2)
  })

  it('masks an email down to its first letter and domain', () => {
    expect(maskEmail('aisha.khan@example.com')).toBe('a•••@example.com')
    expect(maskEmail('not-an-email')).toBe('•••')
  })
})

describe('staff to customer', () => {
  it('delivers a staff reply into the customer chat and hands the next action to the customer', () => {
    const state = caseReducer(aisha(), { type: 'replySent', id: 'demo-1042', text: 'Dear Aisha, ...', at: '10:05', messageId: 'm1' })
    const ticket = findTicket(state, 'demo-1042')!.ticket

    expect(state.chat.messages.at(-1)).toMatchObject({ from: 'agent', author: 'Visa team', text: 'Dear Aisha, ...' })
    expect(state.chat.unreadReplies).toBe(1)
    expect(ticket.status).toBe('Waiting on customer')
    expect(nextOwner(ticket)).toBe('Aisha Khan')
    expect(ticket.timeline.at(-1)?.text).toMatch(/Reply sent/)
  })

  it('clears unread replies when the customer opens the chat', () => {
    const replied = caseReducer(aisha(), { type: 'replySent', id: 'demo-1042', text: 'Hi', at: '10:05', messageId: 'm1' })

    expect(caseReducer(replied, { type: 'chatOpened' }).chat.unreadReplies).toBe(0)
  })

  it('stores a reply to a ticket that is not from this chat on the ticket itself', () => {
    const state = caseReducer(sampleState(), { type: 'replySent', id: '1040', text: 'Dear Maria', at: '10:05', messageId: 'm1' })
    const ticket = findTicket(state, '1040')!.ticket

    expect(ticket.conversation.at(-1)).toEqual({ from: 'agent', text: 'Dear Maria' })
    expect(state.chat.messages).toEqual([])
  })

  it('tells the customer when their ticket is resolved, and nobody owes anything', () => {
    const state = caseReducer(aisha(), { type: 'ticketResolved', id: 'demo-1042', at: '10:10', messageId: 'm2' })
    const ticket = findTicket(state, 'demo-1042')!.ticket

    expect(ticket.status).toBe('Resolved')
    expect(nextOwner(ticket)).toBeNull()
    expect(state.chat.messages.at(-1)).toMatchObject({ from: 'system' })
  })

  it('records a reassignment on the timeline', () => {
    const state = caseReducer(aisha(), { type: 'ticketReassigned', id: 'demo-1042', team: 'Front desk', at: '10:06' })
    const ticket = findTicket(state, 'demo-1042')!.ticket

    expect(ticket.team).toBe('Front desk')
    expect(ticket.timeline.at(-1)?.text).toBe('Reassigned from Visa team to Front desk')
  })
})
