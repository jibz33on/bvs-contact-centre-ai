// How upload states look on the staff side: one place for colour and time format.
import type { UploadStatus } from '../../lib/staffApi'
import type { Tone } from '../../ui/Pill'

export const STATUS_TONE: Record<UploadStatus, Tone> = {
  good: 'ok',
  problem: 'bad',
  expired: 'bad',
  unreadable: 'warn',
  received: 'warn',
  incomplete: 'neutral',
}

export const receivedTime = (iso: string) =>
  new Date(iso).toLocaleString('en-GB', { day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit' })
