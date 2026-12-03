import { describe, expect, it } from 'vitest'
import { SAMPLE_DOCUMENTS } from '../data/sampleDocuments'
import { checkDocument } from './documentChecks'

const TODAY = new Date('2026-12-03')
const check = (id: string, expectedName?: string) =>
  checkDocument(SAMPLE_DOCUMENTS[id].scan, { today: TODAY, expectedName, ref: 'BVS-00000' })

describe('checkDocument', () => {
  it('passes a complete, valid, matching passport', () => {
    const result = check('aisha-passport', 'Aisha Khan')

    expect(result.outcome.status).toBe('passed')
    expect(result.checks.every((c) => c.ok)).toBe(true)
    expect(result.checks.map((c) => c.text)).toContain('MRZ check digits valid')
  })

  it('rejects an expired passport and says what to ask for', () => {
    const result = check('maria-passport', 'Maria Santos')

    expect(result.outcome).toMatchObject({ status: 'rejected', reason: 'Expired on 20 Aug 2025', fix: 'Ask for a valid passport' })
  })

  it('sends a bad MRZ check digit to review, not rejection', () => {
    const result = check('david-passport')

    expect(result.outcome.status).toBe('review')
    expect(result.outcome.reason).toMatch(/MRZ check digit/)
  })

  it('asks for a clearer photo when fields cannot be read', () => {
    const result = check('anika-passport')

    expect(result.outcome.status).toBe('review')
    expect(result.outcome.reason).toBe('Could not read: Name, Expiry date')
    expect(result.outcome.fix).toBe('Ask for a clearer photo')
  })

  it('flags a name that differs from the application, naming the reference', () => {
    const result = check('rahul-visa', 'Rahul Menon')

    expect(result.outcome.status).toBe('review')
    expect(result.outcome.reason).toBe('Name "Rahul Menen" differs from the application ("Rahul Menon")')
  })

  it('says which application the name matched, never "#undefined"', () => {
    const texts = check('noah-eid', 'Noah Reyes').checks.map((c) => c.text)

    expect(texts).toContain('Name matches BVS-00000')
    expect(texts.join(' ')).not.toContain('undefined')
  })

  it('checks the number format of each document type', () => {
    expect(check('fatima-eid').checks.map((c) => c.text)).toContain('ID number format valid')
    expect(check('aisha-visa').checks.map((c) => c.text)).toContain('Visa number format valid')
  })

  it('skips the name check when there is no application to compare with', () => {
    expect(check('noah-passport').checks.some((c) => c.text.startsWith('Name'))).toBe(false)
  })
})
