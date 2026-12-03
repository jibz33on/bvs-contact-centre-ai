// The customer ↔ staff loop through the store: whatever one side promises,
// the other side sees on the same case.
import { describe, expect, it } from 'vitest'
import { respond } from '../lib/assistant'
import { caseReducer, createInitialState } from './caseReducer'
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

const aisha = () => send(createInitialState(), 'Aisha Khan, BVS-10234. My visa is 2 weeks late, this is unacceptable!')

describe('customer to staff', () => {
  it('shows the live chat as the conversation on the new ticket', () => {
    const state = aisha()
    const ticket = findTicket(state, '1042')!.ticket

    expect(conversationFor(state, ticket).map((m) => m.from)).toEqual(['customer', 'ai'])
  })

  it('makes staff the owner of the next action', () => {
    const state = aisha()

    expect(nextOwner(findTicket(state, '1042')!.ticket)).toBe('Visa team')
  })

  it('keeps a moved appointment on the application', () => {
    let state = send(createInitialState(), 'Can I reschedule my appointment? My reference is BVS-10198')
    state = send(state, 'Fri 11 Dec, 09:00')

    expect(allApplications(state)['BVS-10198'].appointment).toBe('Fri 11 Dec, 09:00')
  })
})

describe('staff to customer', () => {
  it('delivers a staff reply into the customer chat and hands the next action to the customer', () => {
    const state = caseReducer(aisha(), { type: 'replySent', id: '1042', text: 'Dear Aisha, ...', at: '10:05', messageId: 'm1' })
    const ticket = findTicket(state, '1042')!.ticket

    expect(state.chat.messages.at(-1)).toMatchObject({ from: 'agent', author: 'Visa team', text: 'Dear Aisha, ...' })
    expect(state.chat.unreadReplies).toBe(1)
    expect(ticket.status).toBe('Waiting on customer')
    expect(nextOwner(ticket)).toBe('Aisha Khan')
    expect(ticket.timeline.at(-1)?.text).toMatch(/Reply sent/)
  })

  it('clears unread replies when the customer opens the chat', () => {
    const replied = caseReducer(aisha(), { type: 'replySent', id: '1042', text: 'Hi', at: '10:05', messageId: 'm1' })

    expect(caseReducer(replied, { type: 'chatOpened' }).chat.unreadReplies).toBe(0)
  })

  it('stores a reply to a ticket that is not from this chat on the ticket itself', () => {
    const state = caseReducer(createInitialState(), { type: 'replySent', id: '1040', text: 'Dear Maria', at: '10:05', messageId: 'm1' })
    const ticket = findTicket(state, '1040')!.ticket

    expect(ticket.conversation.at(-1)).toEqual({ from: 'agent', text: 'Dear Maria' })
    expect(state.chat.messages).toEqual([])
  })

  it('tells the customer when their ticket is resolved, and nobody owes anything', () => {
    const state = caseReducer(aisha(), { type: 'ticketResolved', id: '1042', at: '10:10', messageId: 'm2' })
    const ticket = findTicket(state, '1042')!.ticket

    expect(ticket.status).toBe('Resolved')
    expect(nextOwner(ticket)).toBeNull()
    expect(state.chat.messages.at(-1)).toMatchObject({ from: 'system' })
  })

  it('records a reassignment on the timeline', () => {
    const state = caseReducer(aisha(), { type: 'ticketReassigned', id: '1042', team: 'Documents', at: '10:06' })
    const ticket = findTicket(state, '1042')!.ticket

    expect(ticket.team).toBe('Documents')
    expect(ticket.timeline.at(-1)?.text).toBe('Reassigned from Visa team to Documents')
  })
})
