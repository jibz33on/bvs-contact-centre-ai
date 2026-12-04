// Mock operating history for the dashboard: 30 days of plausible numbers.
// Deterministic (no randomness), so the dashboard and its tests are stable.

export const CATEGORIES = ['Visa status', 'Missing documents', 'Rescheduling', 'General', 'Complaints'] as const
export type Category = (typeof CATEGORIES)[number]

export const REJECTION_REASONS = ['Expired', 'Unreadable', 'Name mismatch', 'Number check failed'] as const
export type RejectionReason = (typeof REJECTION_REASONS)[number]

export interface DayRecord {
  /** ISO date, YYYY-MM-DD */
  date: string
  chat: number
  phone: number
  email: number
  resolvedByAi: number
  escalated: number
  categories: Record<Category, number>
  rejections: Record<RejectionReason, number>
  aiFirstResponseSeconds: number
  staffFirstResponseMinutes: number
  slaMet: number
  slaMissed: number
}

const CATEGORY_SHARE: Record<Category, number> = {
  'Visa status': 0.32,
  'Missing documents': 0.22,
  Rescheduling: 0.18,
  General: 0.17,
  Complaints: 0.11,
}
const AI_RESOLVED_SHARE = 0.68
const SLA_MET_SHARE = 0.9
export const HISTORY_DAYS = 30

function splitByShare(total: number): Record<Category, number> {
  const parts = Object.fromEntries(CATEGORIES.map((c) => [c, Math.round(total * CATEGORY_SHARE[c])])) as Record<Category, number>
  const rounding = total - CATEGORIES.reduce((sum, c) => sum + parts[c], 0)
  return { ...parts, Complaints: parts.Complaints + rounding }
}

/** One day of history. daysAgo 0 is today. Older days have more rejections (checks improve over time). */
function dayRecord(date: Date, daysAgo: number): DayRecord {
  const isWeekend = date.getUTCDay() === 0 || date.getUTCDay() === 6
  const chat = Math.round(122 + 16 * Math.sin(daysAgo / 2.3) - (isWeekend ? 38 : 0))
  const phone = Math.round(chat * 0.33 + (daysAgo % 4))
  const email = Math.round(chat * 0.14)
  const total = chat + phone + email
  const resolvedByAi = Math.round(total * AI_RESOLVED_SHARE)
  const escalated = total - resolvedByAi
  const ageing = daysAgo / HISTORY_DAYS // 0 today → ~1 a month ago
  const slaMet = Math.round(escalated * SLA_MET_SHARE)
  return {
    date: date.toISOString().slice(0, 10),
    chat,
    phone,
    email,
    resolvedByAi,
    escalated,
    categories: splitByShare(total),
    rejections: {
      Expired: Math.round(2 + 2 * ageing + (daysAgo % 3 === 0 ? 1 : 0)),
      Unreadable: Math.round(1 + 2 * ageing + (daysAgo % 2)),
      'Name mismatch': daysAgo % 3 === 1 ? 1 : 0,
      'Number check failed': daysAgo % 5 === 0 ? 1 : 0,
    },
    aiFirstResponseSeconds: 6 + (daysAgo % 4),
    staffFirstResponseMinutes: 150 + ((daysAgo * 7) % 30),
    slaMet,
    slaMissed: escalated - slaMet,
  }
}

/** The last HISTORY_DAYS days, oldest first, ending with today. */
export function buildHistory(today: Date): DayRecord[] {
  return Array.from({ length: HISTORY_DAYS }, (_, i) => {
    const daysAgo = HISTORY_DAYS - 1 - i
    const date = new Date(Date.UTC(today.getUTCFullYear(), today.getUTCMonth(), today.getUTCDate() - daysAgo))
    return dayRecord(date, daysAgo)
  })
}
