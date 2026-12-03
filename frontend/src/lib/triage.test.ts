import { describe, expect, it } from 'vitest'
import { APPLICATIONS } from '../data/applications'
import { dueText, triage } from './triage'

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

  it('routes an attestation complaint to the documents team at Medium', () => {
    const result = triage({ reason: 'complaint', text: 'slow', application: APPLICATIONS['BVS-10198'] })

    expect(result.team).toBe('Documents')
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

  it('hands a confused chat to the front desk at Low', () => {
    expect(triage({ reason: 'not-understood', text: '???' }).priority).toBe('Low')
  })
})

describe('dueText', () => {
  it('turns the SLA for each priority into plain text', () => {
    expect(dueText('High')).toBe('in 2 h')
    expect(dueText('Medium')).toBe('in 4 h')
    expect(dueText('Low')).toBe('in 8 h')
  })
})
