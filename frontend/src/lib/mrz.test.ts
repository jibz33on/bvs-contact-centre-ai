import { describe, expect, it } from 'vitest'
import { buildPassportMrz, checkDigit, mrzProblems } from './mrz'

// The specimen passport from ICAO Doc 9303, part 4.
const ICAO_LINE_2 = 'L898902C36UTO7408122F1204159ZE184226B<<<<<10'

describe('checkDigit', () => {
  it.each([
    ['L898902C3', 6],
    ['740812', 2],
    ['120415', 9],
    ['ZE184226B<<<<<', 1],
  ])('computes %s → %i', (value, digit) => {
    expect(checkDigit(value)).toBe(digit)
  })
})

describe('mrzProblems', () => {
  it('accepts the ICAO specimen', () => {
    expect(mrzProblems(ICAO_LINE_2)).toEqual([])
  })

  it('names the field whose check digit is wrong', () => {
    const brokenExpiry = ICAO_LINE_2.slice(0, 27) + '0' + ICAO_LINE_2.slice(28)

    expect(mrzProblems(brokenExpiry)).toContain('expiry date')
  })

  it('rejects a line of the wrong length', () => {
    expect(mrzProblems('TOO-SHORT')).toEqual(['line length'])
  })
})

describe('buildPassportMrz', () => {
  const person = {
    surname: 'KHAN',
    givenNames: 'AISHA',
    number: 'U12345678',
    nationality: 'UTO',
    birth: '920314',
    sex: 'F' as const,
    expiry: '310609',
  }

  it('builds two 44-character lines that pass their own checks', () => {
    const [line1, line2] = buildPassportMrz(person)

    expect(line1).toHaveLength(44)
    expect(line1.startsWith('P<UTOKHAN<<AISHA')).toBe(true)
    expect(mrzProblems(line2)).toEqual([])
  })

  it('can build a deliberately broken line for the bad-scan sample', () => {
    const [, line2] = buildPassportMrz({ ...person, breakCheckDigit: true })

    expect(mrzProblems(line2)).not.toEqual([])
  })
})
