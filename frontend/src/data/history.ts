// The dashboard's day-by-day records. Until the backend serves real history, every
// past day is empty and only what happens in this session is counted (on today).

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

export const HISTORY_DAYS = 30

const NO_CATEGORIES = Object.fromEntries(CATEGORIES.map((c) => [c, 0])) as Record<Category, number>
const NO_REJECTIONS = Object.fromEntries(REJECTION_REASONS.map((r) => [r, 0])) as Record<RejectionReason, number>

function emptyDay(date: Date): DayRecord {
  return {
    date: date.toISOString().slice(0, 10),
    chat: 0,
    phone: 0,
    email: 0,
    resolvedByAi: 0,
    escalated: 0,
    categories: { ...NO_CATEGORIES },
    rejections: { ...NO_REJECTIONS },
    aiFirstResponseSeconds: 0,
    staffFirstResponseMinutes: 0,
    slaMet: 0,
    slaMissed: 0,
  }
}

/** The last HISTORY_DAYS days, oldest first, ending with today, all empty. */
export function emptyHistory(today: Date): DayRecord[] {
  return Array.from({ length: HISTORY_DAYS }, (_, i) => {
    const daysAgo = HISTORY_DAYS - 1 - i
    return emptyDay(new Date(Date.UTC(today.getUTCFullYear(), today.getUTCMonth(), today.getUTCDate() - daysAgo)))
  })
}
