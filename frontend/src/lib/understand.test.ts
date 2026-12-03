import { describe, expect, it } from 'vitest'
import { understand } from './understand'

describe('understand', () => {
  it.each([
    ['My visa is 2 weeks late, this is unacceptable!', 'complaint'],
    ['I want to talk to a person', 'human'],
    ['Can I reschedule my appointment?', 'reschedule'],
    ['Which documents are missing from my file?', 'missing-documents'],
    ['What is the status of my application?', 'status'],
    ['How much does a visit visa cost?', 'faq'],
    ['What documents do I need for degree attestation?', 'faq'],
    ['Hello', 'greeting'],
    ['Aisha Khan, BVS-10234', 'details'],
    ['purple elephant', 'unknown'],
    ['أريد أن أعرف حالة طلبي', 'unsupported-language'],
  ])('reads "%s" as %s', (text, intent) => {
    expect(understand(text).intent).toBe(intent)
  })

  it('picks out the reference and the name', () => {
    const result = understand('Hi, my name is Aisha Khan and my reference is bvs 10234')

    expect(result.ref).toBe('BVS-10234')
    expect(result.name).toBe('Aisha Khan')
  })

  it('does not mistake "I am angry" for a name', () => {
    expect(understand('I am angry about this').name).toBeUndefined()
  })

  it('flags urgency and frustration', () => {
    const result = understand('I fly on Saturday and my visa is still not ready!')

    expect(result.urgent).toBe(true)
    expect(result.frustrated).toBe(true)
  })

  it('gives no confidence when it did not understand', () => {
    expect(understand('purple elephant').confidence).toBeNull()
  })

  it('is more confident with more evidence', () => {
    const weak = understand('my visa is late').confidence ?? 0
    const strong = understand('my visa is late, unacceptable, I want to complain BVS-10234').confidence ?? 0

    expect(strong).toBeGreaterThan(weak)
    expect(strong).toBeLessThanOrEqual(0.97)
  })
})
