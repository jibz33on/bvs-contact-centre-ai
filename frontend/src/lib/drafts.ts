// Builds the suggested staff reply in three tones from the same content.
import type { Team } from '../store/types'

export type Tone = 'standard' | 'short' | 'formal'

export const TONES: ReadonlyArray<{ id: Tone; label: string }> = [
  { id: 'standard', label: 'Standard' },
  { id: 'short', label: 'Short' },
  { id: 'formal', label: 'Formal' },
]

export interface DraftInput {
  customerName: string
  team: Team
  /** The message, one sentence per item. */
  body: readonly string[]
}

const SHORT_SENTENCES = 2

export function draftReply({ customerName, team, body }: DraftInput, tone: Tone): string {
  const firstName = customerName.split(' ')[0]
  switch (tone) {
    case 'short':
      return `Hi ${firstName}, ${body.slice(0, SHORT_SENTENCES).join(' ')}\n\nThanks, ${team}`
    case 'formal':
      return `Dear ${customerName},\n\n${body.join(' ')}\n\nKind regards,\n${team}`
    case 'standard':
      return `Dear ${firstName},\n\n${body.join(' ')}\n\nBest regards,\n${team}`
  }
}

/** Where a staff reply goes, told truthfully. Saved tickets email the last reply on resolve. */
export function replyNote({ onChat, persistent }: { onChat: boolean; persistent: boolean }): string {
  if (!persistent) return onChat ? 'Appears in the customer’s chat.' : 'Saved on this demo ticket only.'
  return onChat
    ? 'Appears in the customer’s chat, and is emailed when you mark the ticket resolved.'
    : 'Emailed to the customer when you mark the ticket resolved (if they gave an email).'
}
