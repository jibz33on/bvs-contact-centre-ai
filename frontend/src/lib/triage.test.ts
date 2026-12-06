import { describe, expect, it } from 'vitest'
import { APPLICATIONS } from '../data/applications'
import { SEED_TICKETS } from '../testing/sampleTickets'
import type { Ticket } from '../store/types'
import { deadlineFor, dueLabel, escalation, triage } from './triage'

describe('triage', () => {
  it('makes a long-delayed complaint High for the visa team', () => {
    const result = triage({ reason: 'complaint', text: 'late', application: APPLICATIONS['BVS-10234'] })

    expect(result.priority).toBe('High')
    expect(result.team).toBe('Visa team')
    expect(result.rule).toMatch(/10 days/)
    expect(result.nextAction).toMatch(/passport copy/)
  })

  it('sends a payment complaint to Finance', () => {
    const result = triage({ reason: 'complaint', text: 'my refund never arrived', application: APPLICATIONS['BVS-10031'] })

    expect(result.team).toBe('Finance')
    expect(result.priority).toBe('High')
  })

  it('routes an attestation complaint to the Front desk at Medium', () => {
    const result = triage({ reason: 'complaint', text: 'slow', application: APPLICATIONS['BVS-10198'] })

    expect(result.team).toBe('Front desk')
    expect(result.priority).toBe('Medium')
  })

  it('makes urgent travel High', () => {
    expect(triage({ reason: 'urgent-travel', text: 'I fly Saturday', application: APPLICATIONS['BVS-10311'] }).priority).toBe(
      'High',
    )
  })

  it('asks for an Arabic-speaking agent for an Arabic message', () => {
    const result = triage({ reason: 'unsupported-language', text: 'مرحبا' })

    expect(result.team).toBe('Front desk')
    expect(result.nextAction).toMatch(/Arabic/)
  })

  it('sends a failed document check to the Front desk at Medium', () => {
    const result = triage({ reason: 'document-failed', text: 'Passport expired' })

    expect(result).toMatchObject({ team: 'Front desk', priority: 'Medium', rule: 'Document check failed → Front desk, Medium' })
  })

  it('hands a confused chat to the front desk at Low', () => {
    expect(triage({ reason: 'not-understood', text: '???' }).priority).toBe('Low')
  })
})

const NOW = new Date('2026-12-05T10:00:00Z')
const at = (minutes: number) => new Date(NOW.getTime() + minutes * 60_000).toISOString()
const open = (changes: Partial<Ticket>): Ticket => ({ ...SEED_TICKETS[1], status: 'Open', escalation: undefined, ...changes })

describe('deadlineFor', () => {
  it('gives each priority its reply time from now', () => {
    expect(deadlineFor('High', NOW)).toBe(at(120))
    expect(deadlineFor('Medium', NOW)).toBe(at(240))
    expect(deadlineFor('Low', NOW)).toBe(at(480))
  })
})

describe('dueLabel', () => {
  it('counts down to the deadline in plain words', () => {
    expect(dueLabel({ dueAt: at(190) }, NOW)).toBe('in 3 h 10 m')
    expect(dueLabel({ dueAt: at(45) }, NOW)).toBe('in 45 m')
    expect(dueLabel({ dueAt: at(120) }, NOW)).toBe('in 2 h')
  })

  it('rounds the time left down, like a countdown, so a fresh 2 hour deadline reads "in 2 h"', () => {
    expect(dueLabel({ dueAt: at(120.5) }, NOW)).toBe('in 2 h')
    expect(dueLabel({ dueAt: at(119.5) }, NOW)).toBe('in 1 h 59 m')
  })

  it('never says "in 0 m" in the last minute', () => {
    expect(dueLabel({ dueAt: at(0.5) }, NOW)).toBe('in 1 m')
  })

  it('says how late an overdue ticket is', () => {
    expect(dueLabel({ dueAt: at(-25) }, NOW)).toBe('Overdue 25 m')
    expect(dueLabel({ dueAt: at(-65) }, NOW)).toBe('Overdue 1 h 5 m')
  })

  it('shows a dash when there is no deadline', () => {
    expect(dueLabel({ dueAt: null }, NOW)).toBe('—')
  })
})

describe('escalation', () => {
  it('does nothing before the deadline', () => {
    expect(escalation(open({ priority: 'Low', dueAt: at(10) }), NOW)).toBeNull()
  })

  it('moves an overdue Low ticket to Medium with a new 4 hour deadline', () => {
    const ticket = open({ priority: 'Low', dueAt: at(-25) })

    const result = escalation(ticket, NOW)!

    expect(result.changes).toMatchObject({ priority: 'Medium', dueAt: at(240), escalation: 'raised' })
    expect(result.changes.timeline?.at(-1)?.text).toBe('Escalated automatically: overdue by 25 m · Low → Medium')
    expect(result.changes.timeline?.slice(0, -1)).toEqual(ticket.timeline)
  })

  it('moves an overdue Medium ticket to High with a new 2 hour deadline', () => {
    const result = escalation(open({ priority: 'Medium', dueAt: at(-70) }), NOW)!

    expect(result.changes).toMatchObject({ priority: 'High', dueAt: at(120), escalation: 'raised' })
    expect(result.event).toMatch(/escalated: Medium → High/)
  })

  it('sends an overdue High ticket to the supervisor and keeps it High', () => {
    const result = escalation(open({ priority: 'High', dueAt: at(-25) }), NOW)!

    expect(result.changes.priority).toBeUndefined()
    expect(result.changes.escalation).toBe('supervisor')
    expect(result.changes.timeline?.at(-1)?.text).toBe('Escalated to supervisor: overdue by 25 m')
  })

  it('escalates to the supervisor only once', () => {
    expect(escalation(open({ priority: 'High', dueAt: at(-25), escalation: 'supervisor' }), NOW)).toBeNull()
  })

  it('leaves tickets waiting on the customer or closed alone', () => {
    expect(escalation(open({ status: 'Waiting on customer', dueAt: at(-25) }), NOW)).toBeNull()
    expect(escalation(open({ status: 'Resolved', dueAt: at(-25) }), NOW)).toBeNull()
    expect(escalation(open({ dueAt: null }), NOW)).toBeNull()
  })
})
