import { describe, expect, it } from 'vitest'
import { APPLICATIONS } from '../data/applications'
import { SEED_TICKETS } from '../testing/sampleTickets'
import type { CaseAction, ChatMemory, Ticket } from '../store/types'
import { respond, type Turn } from './assistant'

const FRESH: ChatMemory = { misunderstood: 0 }
const AISHA_LINE = 'Aisha Khan, BVS-10234. My visa is 2 weeks late, this is unacceptable!'

function turn(text: string, memory: ChatMemory = FRESH, tickets: readonly Ticket[] = SEED_TICKETS): Turn {
  let n = 0
  return respond({ text, memory, applications: APPLICATIONS, tickets, now: '10:00', newId: () => `id-${++n}` })
}

/** Plays several messages in a row, carrying memory and created tickets forward. */
function conversation(...texts: string[]): Turn[] {
  let memory = FRESH
  let tickets = [...SEED_TICKETS]
  return texts.map((text) => {
    const result = turn(text, memory, tickets)
    memory = result.memory
    tickets = [...createdTickets(result), ...tickets]
    return result
  })
}

const createdTickets = (t: Turn) =>
  t.actions.flatMap((a: CaseAction) => (a.type === 'ticketCreated' ? [a.ticket] : []))

describe("Aisha's complaint", () => {
  const result = turn(AISHA_LINE)
  const [ticket] = createdTickets(result)

  it('creates ticket #demo-1042, High, for the visa team, linked to her application', () => {
    expect(ticket).toMatchObject({
      id: 'demo-1042',
      customer: 'Aisha Khan',
      ref: 'BVS-10234',
      priority: 'High',
      team: 'Visa team',
      channel: 'Chat',
      status: 'Open',
    })
    expect(result.memory.ticketId).toBe('demo-1042')
  })

  it('tells her the ticket number, the blocker and when to expect a reply', () => {
    expect(result.reply).toContain('#demo-1042')
    expect(result.reply).toContain('passport copy')
    expect(result.reply).toMatch(/within 2 hours/)
  })

  it('shows what it understood, including the matched application', () => {
    expect(result.understood).toMatch(/^Complaint · \d+% · matched BVS-10234 \(Aisha Khan\) · frustrated/)
  })

  it('logs the automation steps for the staff console', () => {
    const events = result.actions.filter((a) => a.type === 'eventLogged')
    expect(events.length).toBeGreaterThanOrEqual(3)
  })

  it('offers a link to the same ticket in the staff console', () => {
    expect(result.chips).toContainEqual(expect.objectContaining({ to: '/staff/tickets/demo-1042' }))
  })

  it('does not create a second ticket when she complains again', () => {
    const [, again] = conversation(AISHA_LINE, 'This is taking too long!')

    expect(createdTickets(again)).toEqual([])
    expect(again.reply).toContain('#demo-1042')
  })
})

describe('asking for details', () => {
  it('asks for a reference first, then finishes the complaint', () => {
    const [first, second] = conversation('My visa is late, this is terrible', 'Aisha Khan, BVS-10234')

    expect(first.reply).toMatch(/reference/i)
    expect(createdTickets(first)).toEqual([])
    expect(createdTickets(second)[0]?.id).toBe('demo-1042')
  })

  it('says so when the reference does not exist', () => {
    expect(turn('Status of BVS-99999 please').reply).toMatch(/couldn't find BVS-99999/)
  })
})

describe('identity', () => {
  it('will not show someone else’s application under a different name', () => {
    const [, other] = conversation(AISHA_LINE, 'What is the status of BVS-10102?')

    expect(other.reply).not.toContain('Approved')
    expect(other.reply).toMatch(/isn't under the name Aisha Khan/)
    expect(other.memory.ref).toBe('BVS-10234')
  })

  it('does not greet an unnamed visitor with the application owner’s name', () => {
    const result = turn('What is the status of BVS-10102?')

    expect(result.reply).toContain('Approved')
    expect(result.reply).not.toContain('Omar')
  })
})

describe('hand-off always creates a ticket', () => {
  it('for a request to talk to a person, even without details', () => {
    const result = turn('I want to talk to a person')

    expect(createdTickets(result)[0]).toMatchObject({ id: 'demo-1042', team: 'Front desk' })
    expect(result.reply).toContain('#demo-1042')
  })

  it('after two messages it cannot understand', () => {
    const [first, second] = conversation('purple elephant', 'banana keyboard')

    expect(createdTickets(first)).toEqual([])
    expect(createdTickets(second)[0]?.rule).toMatch(/Not understood twice/)
  })

  it('for a message in Arabic', () => {
    const result = turn('أريد أن أعرف حالة طلبي')

    expect(createdTickets(result)[0]?.nextAction).toMatch(/Arabic/)
    expect(result.understood).toMatch(/Arabic/)
  })
})

describe('rescheduling', () => {
  it('offers slots, then saves the chosen one on the application', () => {
    const [offer, pick] = conversation('Can I reschedule my appointment? My reference is BVS-10198', 'Thu 10 Dec, 11:30')

    expect(offer.chips.map((c) => c.say)).toContain('Thu 10 Dec, 11:30')
    expect(pick.actions).toContainEqual({
      type: 'applicationUpdated',
      ref: 'BVS-10198',
      changes: { appointment: 'Thu 10 Dec, 11:30' },
    })
    expect(pick.reply).toMatch(/Thu 10 Dec, 11:30/)
    expect(pick.memory.offeredSlots).toBeUndefined()
  })

  it('labels a slot pick as understood and does not count it as a miss', () => {
    const [, pick] = conversation('Can I reschedule my appointment? My reference is BVS-10198', 'Thu 10 Dec, 11:30')

    expect(pick.understood).toBe('Picked a slot · Thu 10 Dec, 11:30')
    expect(pick.memory.misunderstood).toBe(0)
  })
})

describe('answers', () => {
  it('answers a degree attestation question from the right FAQ entry with its source', () => {
    const result = turn('What documents do I need for degree attestation?')

    expect(result.reply).toContain('degree certificate')
    expect(result.reply).toContain('Source: FAQ · Degree attestation')
    expect(createdTickets(result)).toEqual([])
  })

  it('tells a customer what is blocking their application', () => {
    expect(turn('Status of BVS-10177 please').reply).toContain('valid passport')
  })

  it('escalates urgent travel as High', () => {
    const result = turn('I fly on Saturday, any news on BVS-10311?')

    expect(createdTickets(result)[0]?.priority).toBe('High')
  })
})
