import { describe, expect, it } from 'vitest'
import { draftReply } from './drafts'

const input = {
  customerName: 'Aisha Khan',
  team: 'Visa team' as const,
  body: [
    'I am sorry for the delay to application BVS-10234.',
    'It is on hold only because we are missing your passport copy.',
    'Once you send it, we will update you within 24 hours.',
  ],
}

describe('draftReply', () => {
  it('writes a friendly standard reply with the first name', () => {
    const text = draftReply(input, 'standard')

    expect(text.startsWith('Dear Aisha,')).toBe(true)
    expect(text).toContain('within 24 hours')
    expect(text).toMatch(/Visa team$/)
  })

  it('keeps the short reply to the first two sentences', () => {
    const text = draftReply(input, 'short')

    expect(text.startsWith('Hi Aisha,')).toBe(true)
    expect(text).not.toContain('within 24 hours')
  })

  it('uses the full name and a formal closing for the formal reply', () => {
    const text = draftReply(input, 'formal')

    expect(text.startsWith('Dear Aisha Khan,')).toBe(true)
    expect(text).toContain('Kind regards')
  })
})
