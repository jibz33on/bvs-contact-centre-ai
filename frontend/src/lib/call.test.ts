import { describe, expect, it } from 'vitest'
import { APPLICATIONS } from '../data/applications'
import { SEED_TICKETS } from '../testing/sampleTickets'
import type { CaseAction } from '../store/types'
import { CALL_SCRIPT, finishCall, insightsAfter, pauseBefore } from './call'

const finish = (tickets = SEED_TICKETS) => {
  let n = 0
  return finishCall({ tickets, applications: APPLICATIONS, now: '11:00', newId: () => `id-${++n}` })
}
const createdTicket = (actions: CaseAction[]) => actions.flatMap((a) => (a.type === 'ticketCreated' ? [a.ticket] : []))[0]

describe('call script', () => {
  it('learns more about the caller as each line is heard', () => {
    expect(insightsAfter(0)).toEqual({})
    expect(insightsAfter(2)).toMatchObject({ caller: 'Yusuf Rahman', ref: 'BVS-10311' })
    expect(insightsAfter(CALL_SCRIPT.length)).toMatchObject({ priority: 'High', travel: 'Sat 5 Dec (in 1 day)', sentiment: 'Anxious' })
  })

  it('promises a call back that matches the High priority SLA', () => {
    const promise = CALL_SCRIPT.find((l) => l.text.includes('call you back'))

    expect(promise?.text).toMatch(/within 2 hours/)
  })
})

describe('finishCall', () => {
  const { ticketId, actions } = finish()
  const ticket = createdTicket(actions)

  it('creates the next ticket as a High phone ticket for the visa team', () => {
    expect(ticketId).toBe('demo-1042')
    expect(ticket).toMatchObject({ id: 'demo-1042', channel: 'Phone', priority: 'High', team: 'Visa team', customer: 'Yusuf Rahman', ref: 'BVS-10311' })
  })

  it('stores the call transcript on the ticket', () => {
    expect(ticket.conversation).toHaveLength(CALL_SCRIPT.length)
    expect(ticket.conversation[1]).toEqual({ from: 'customer', text: `[00:06] ${CALL_SCRIPT[1].text}` })
  })

  it('keeps the call-back open after the SMS is sent', () => {
    expect(ticket.timeline.map((t) => t.text)).toContain('SMS acknowledgement sent to +971 5• ••• ••33')
    expect(ticket.status).toBe('Open')
    expect(ticket.nextAction).toMatch(/Call the customer/)
  })

  it('drafts a reply that promises nothing on the embassy’s behalf', () => {
    expect(ticket.replyBody?.join(' ')).not.toMatch(/embassy/i)
  })

  it('takes the next free number when #1042 already exists', () => {
    const existing = { ...SEED_TICKETS[0], id: 'demo-1042' }

    expect(finish([existing, ...SEED_TICKETS]).ticketId).toBe('demo-1043')
  })
})

describe('pauseBefore', () => {
  it('starts quickly and gives longer lines more time to be read', () => {
    expect(pauseBefore(0)).toBe(600)
    expect(pauseBefore(5)).toBeGreaterThan(pauseBefore(2))
  })

  it('stays between 1.6 and 4.5 seconds after the first line', () => {
    for (let step = 1; step < CALL_SCRIPT.length; step++) {
      expect(pauseBefore(step)).toBeGreaterThanOrEqual(1600)
      expect(pauseBefore(step)).toBeLessThanOrEqual(4500)
    }
  })
})
