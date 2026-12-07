import { describe, expect, it } from 'vitest'
import { draftReply, replyNote } from './drafts'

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

describe('replyNote', () => {
  it('says a saved reply is emailed when the ticket is resolved', () => {
    expect(replyNote({ onChat: false, persistent: true })).toBe(
      'Emailed to the customer when you mark the ticket resolved (if they gave an email).',
    )
  })

  it('says a reply also appears in a chat that is open in this browser', () => {
    expect(replyNote({ onChat: true, persistent: true })).toBe(
      'Appears in the customer’s chat, and is emailed when you mark the ticket resolved.',
    )
  })

  it('never claims an email for a demo-only ticket', () => {
    expect(replyNote({ onChat: false, persistent: false })).toBe('Saved on this demo ticket only.')
    expect(replyNote({ onChat: true, persistent: false })).toBe('Appears in the customer’s chat.')
  })

  it('never says the email is simulated', () => {
    for (const onChat of [true, false]) {
      for (const persistent of [true, false]) {
        expect(replyNote({ onChat, persistent })).not.toMatch(/simulated/i)
      }
    }
  })
})
