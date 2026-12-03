import { describe, expect, it } from 'vitest'
import { matchFaq } from './faq'

describe('matchFaq', () => {
  it.each([
    ['How do I renew my Emirates ID?', 'emirates-id-renewal'],
    ['How much does a visit visa cost?', 'fees'],
    ['What are your opening hours?', 'opening-hours'],
    ['What documents do I need for degree attestation?', 'degree-attestation'],
  ])('answers "%s" from %s', (question, id) => {
    expect(matchFaq(question)?.entry.id).toBe(id)
  })

  it('does not answer degree attestation with the Emirates ID entry', () => {
    expect(matchFaq('How long does degree attestation take?')?.entry.id).not.toBe('emirates-id-renewal')
  })

  it('returns nothing when no entry fits', () => {
    expect(matchFaq('Can you recommend a restaurant?')).toBeNull()
  })

  it('scores a closer match higher', () => {
    const loose = matchFaq('attestation')?.score ?? 0
    const close = matchFaq('degree certificate attestation from my university')?.score ?? 0

    expect(close).toBeGreaterThan(loose)
  })
})
