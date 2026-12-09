import { describe, expect, it } from 'vitest'
import { aiBadge, correctedNote, mrzBadge, mrzSays, mrzSummary } from './labels'

describe('field badges in plain words', () => {
  it('says whether the passport code confirms a field', () => {
    expect(mrzBadge('match', true)).toEqual({ text: '✓ Confirmed by passport code', tone: 'ok' })
    expect(mrzBadge('differ', true)).toEqual({ text: '✗ Passport code shows something else', tone: 'bad' })
    expect(mrzBadge('match', false)).toEqual({ text: 'Agrees with passport code (not confirmed)', tone: 'warn' })
    expect(mrzBadge('differ', false)).toEqual({ text: 'Differs from passport code (not confirmed)', tone: 'bad' })
    expect(mrzBadge('not_checked', true)).toEqual({ text: 'Not checked against passport code', tone: 'neutral' })
    expect(mrzBadge(undefined)).toEqual({ text: 'Not checked against passport code', tone: 'neutral' })
  })

  it('warns when the passport code check digit says the value is misread', () => {
    expect(mrzBadge('match', false, true)).toEqual({ text: "⚠ Passport code check digit doesn't match: check by eye", tone: 'warn' })
  })

  it("labels the AI's confidence and leaves it out when there is none", () => {
    expect(aiBadge('high')).toEqual({ text: 'AI confidence: high', tone: 'ok' })
    expect(aiBadge('medium')).toEqual({ text: 'AI confidence: medium', tone: 'warn' })
    expect(aiBadge('low')).toEqual({ text: 'AI confidence: low', tone: 'bad' })
    expect(aiBadge(undefined)).toBeNull()
    expect(aiBadge('certain')).toBeNull()
  })

  it('shows what the passport code says only where it differs', () => {
    expect(mrzSays('differ', '2034-08-15', true)).toBe('The passport code shows 2034-08-15 (confirmed).')
    expect(mrzSays('differ', 'PETER', false)).toBe('The passport code seems to show PETER (not confirmed).')
    expect(mrzSays('match', '2034-08-15', true)).toBeNull()
    expect(mrzSays('differ', undefined, true)).toBeNull()
  })

  it('explains an automatic fix with both values', () => {
    expect(correctedNote('2024-08-15', '2034-08-15')).toBe(
      'Fixed automatically: the AI read 2024-08-15, but the passport code confirms 2034-08-15.',
    )
    expect(correctedNote(undefined, '2034-08-15')).toBeNull()
  })

  it('sums up the passport code check in one plain sentence', () => {
    expect(mrzSummary('passed')).toMatch(/read and confirmed/)
    expect(mrzSummary('unverified')).toMatch(/part of it could not be confirmed/)
    expect(mrzSummary('failed')).toMatch(/could not be read clearly/)
    expect(mrzSummary('not_found')).toMatch(/No passport code was found/)
  })
})
