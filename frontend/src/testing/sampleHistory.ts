// Test-only: 30 days of plausible, deterministic numbers for the dashboard maths tests.
import { CATEGORIES, HISTORY_DAYS, type Category, type DayRecord } from '../data/history'

const CATEGORY_SHARE: Record<Category, number> = {
  'Visa status': 0.32,
  'Missing documents': 0.22,
  Rescheduling: 0.18,
  General: 0.17,
  Complaints: 0.11,
}
const AI_RESOLVED_SHARE = 0.68
const SLA_MET_SHARE = 0.9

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
export function sampleHistory(today: Date): DayRecord[] {
  return Array.from({ length: HISTORY_DAYS }, (_, i) => {
    const daysAgo = HISTORY_DAYS - 1 - i
    const date = new Date(Date.UTC(today.getUTCFullYear(), today.getUTCMonth(), today.getUTCDate() - daysAgo))
    return dayRecord(date, daysAgo)
  })
}
