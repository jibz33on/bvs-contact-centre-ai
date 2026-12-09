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

export interface Badge {
  text: string
  tone: Tone
}

const AI_TONE: Record<string, Tone> = { high: 'ok', medium: 'warn', low: 'bad' }

// "Passport code" is the two lines of letters, numbers and < at the bottom of the photo
// page (the MRZ). Parts of it carry check digits, so a value read from it can be confirmed.

/** Checked by our rules: does the passport code confirm what the AI read on the page? */
export function mrzBadge(check: string | undefined, isConfirmed = true, isCheckFailed = false): Badge {
  // The code's check digit for this field doesn't add up: the value or the digit itself
  // was misread, so neither can be trusted without a look.
  if (isCheckFailed) return { text: "⚠ Passport code check digit doesn't match: check by eye", tone: 'warn' }
  if (check !== 'match' && check !== 'differ') {
    return { text: 'Not checked against passport code', tone: 'neutral' }
  }
  if (!isConfirmed) {
    return check === 'match'
      ? { text: 'Agrees with passport code (not confirmed)', tone: 'warn' }
      : { text: 'Differs from passport code (not confirmed)', tone: 'bad' }
  }
  return check === 'match'
    ? { text: '✓ Confirmed by passport code', tone: 'ok' }
    : { text: '✗ Passport code shows something else', tone: 'bad' }
}

/** Where the page reading and the passport code disagree, what the code shows. */
export function mrzSays(check: string | undefined, value: string | undefined, isConfirmed: boolean): string | null {
  if (check !== 'differ' || !value) return null
  return isConfirmed
    ? `The passport code shows ${value} (confirmed).`
    : `The passport code seems to show ${value} (not confirmed).`
}

/** A page reading the passport code proved wrong and replaced; both values stay visible. */
export function correctedNote(pageValue: string | undefined, value: string | null): string | null {
  if (!pageValue || !value) return null
  return `Fixed automatically: the AI read ${pageValue}, but the passport code confirms ${value}.`
}

/** Not checked by anyone: how sure the AI said it was. */
export function aiBadge(level: string | undefined): Badge | null {
  if (!level || !(level in AI_TONE)) return null
  return { text: `AI confidence: ${level}`, tone: AI_TONE[level] }
}

const MRZ_SUMMARY: Record<string, string> = {
  passed: 'The passport code at the bottom of the page was read and confirmed. Each field is checked against it.',
  unverified:
    'The passport code at the bottom of the page was read, but part of it could not be confirmed. Fields marked "Confirmed" are certain; the rest are only likely.',
  failed: 'The passport code at the bottom of the page could not be read clearly, so the fields were not checked against it.',
  not_found: 'No passport code was found at the bottom of the page, so the fields were not checked against it.',
}

export const mrzSummary = (status: string) => MRZ_SUMMARY[status] ?? MRZ_SUMMARY.not_found
