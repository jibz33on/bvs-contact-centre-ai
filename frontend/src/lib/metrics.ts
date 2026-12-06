// Turns the day-by-day history plus this session's live activity into the numbers the
// dashboard shows. Pure: the backend can later compute the same shape from the database.
import { CATEGORIES, REJECTION_REASONS, type DayRecord, type RejectionReason } from '../data/history'
import type { CheckKind } from './documentChecks'

export type Period = 7 | 30

/** What happened in this demo session; added on top of today's history. */
export interface LiveActivity {
  chat: number
  phone: number
  email: number
  resolvedByAi: number
  escalated: number
  categories: Partial<Record<string, number>>
  rejections: Partial<Record<RejectionReason, number>>
}

export const NO_LIVE_ACTIVITY: LiveActivity = {
  chat: 0,
  phone: 0,
  email: 0,
  resolvedByAi: 0,
  escalated: 0,
  categories: {},
  rejections: {},
}

export interface DashboardMetrics {
  period: Period
  totals: { requests: number; chat: number; phone: number; email: number }
  resolvedByAi: number
  escalated: number
  requestsByDay: { labels: string[]; chat: number[]; phone: number[]; email: number[] }
  categories: Array<{ name: string; count: number }>
  commonIssues: Array<{ text: string; category: string; count: number }>
  rejections: { labels: string[]; series: Record<RejectionReason, number[]> }
  response: { aiSeconds: number; staffMinutes: number; slaMetShare: number }
}

const KIND_TO_REASON: Record<CheckKind, RejectionReason> = {
  expired: 'Expired',
  unreadable: 'Unreadable',
  name: 'Name mismatch',
  mrz: 'Number check failed',
  format: 'Number check failed',
}
export const rejectionReasonFor = (kind: CheckKind): RejectionReason => KIND_TO_REASON[kind]

/** The most frequent question inside each category, as a share of that category. */
const COMMON_ISSUES: ReadonlyArray<{ text: string; category: string; share: number }> = [
  { text: 'Where is my visa application?', category: 'Visa status', share: 0.72 },
  { text: 'Which documents are missing?', category: 'Missing documents', share: 0.7 },
  { text: 'Change my appointment date', category: 'Rescheduling', share: 0.85 },
  { text: 'Delay complaint', category: 'Complaints', share: 0.8 },
  { text: 'Emirates ID renewal steps', category: 'General', share: 0.5 },
]

const DAYS_PER_WEEK = 7
const sum = (xs: readonly number[]) => xs.reduce((a, b) => a + b, 0)

function dayLabel(iso: string, isToday: boolean, period: Period): string {
  if (isToday) return 'Today'
  const date = new Date(`${iso}T00:00:00Z`)
  return period === 7
    ? date.toLocaleDateString('en-GB', { weekday: 'short', timeZone: 'UTC' })
    : date.toLocaleDateString('en-GB', { day: 'numeric', month: 'short', timeZone: 'UTC' })
}

/** Applies the live session to the last day (today). */
function withLive(days: DayRecord[], live: LiveActivity): DayRecord[] {
  const today = days[days.length - 1]
  const rejections = { ...today.rejections }
  for (const reason of REJECTION_REASONS) rejections[reason] += live.rejections[reason] ?? 0
  const categories = { ...today.categories }
  for (const name of CATEGORIES) categories[name] += live.categories[name] ?? 0
  const updated: DayRecord = {
    ...today,
    chat: today.chat + live.chat,
    phone: today.phone + live.phone,
    email: today.email + live.email,
    resolvedByAi: today.resolvedByAi + live.resolvedByAi,
    escalated: today.escalated + live.escalated,
    categories,
    rejections,
  }
  return [...days.slice(0, -1), updated]
}

const WEEKS_SHOWN = 4

/** Per day for a week; four full weeks for a month, so every bar covers the same span. */
function rejectionBuckets(days: DayRecord[], period: Period): DashboardMetrics['rejections'] {
  const groups: DayRecord[][] =
    period === 7
      ? days.map((d) => [d])
      : Array.from({ length: WEEKS_SHOWN }, (_, i) =>
          days.slice(days.length - (i + 1) * DAYS_PER_WEEK, days.length - i * DAYS_PER_WEEK),
        ).reverse()
  const labels = groups.map((g, i) =>
    period === 7 ? dayLabel(g[0].date, i === groups.length - 1, period) : i === groups.length - 1 ? 'This week' : `Week of ${dayLabel(g[0].date, false, 30)}`,
  )
  const series = Object.fromEntries(
    REJECTION_REASONS.map((r) => [r, groups.map((g) => sum(g.map((d) => d.rejections[r])))]),
  ) as Record<RejectionReason, number[]>
  return { labels, series }
}

export function dashboardMetrics(history: readonly DayRecord[], live: LiveActivity, period: Period): DashboardMetrics {
  const days = withLive(history.slice(-period), live)
  const chat = days.map((d) => d.chat)
  const phone = days.map((d) => d.phone)
  const email = days.map((d) => d.email)
  const escalated = sum(days.map((d) => d.escalated))
  const slaMet = sum(days.map((d) => d.slaMet))
  const slaTotal = slaMet + sum(days.map((d) => d.slaMissed))

  const categoryTotals = CATEGORIES.map((name) => ({ name, count: sum(days.map((d) => d.categories[name])) }))
  const extraCategories = Object.entries(live.categories)
    .filter(([name]) => !(CATEGORIES as readonly string[]).includes(name))
    .map(([name, count]) => ({ name, count: count ?? 0 }))

  const categories = [...categoryTotals, ...extraCategories].sort((a, b) => b.count - a.count)
  const countOf = (name: string) => categories.find((c) => c.name === name)?.count ?? 0
  const commonIssues = COMMON_ISSUES.map((i) => ({ text: i.text, category: i.category, count: Math.round(countOf(i.category) * i.share) })).sort(
    (a, b) => b.count - a.count,
  )

  return {
    period,
    totals: { requests: sum(chat) + sum(phone) + sum(email), chat: sum(chat), phone: sum(phone), email: sum(email) },
    resolvedByAi: sum(days.map((d) => d.resolvedByAi)),
    escalated,
    requestsByDay: { labels: days.map((d, i) => dayLabel(d.date, i === days.length - 1, period)), chat, phone, email },
    categories,
    commonIssues,
    rejections: rejectionBuckets(days, period),
    response: {
      aiSeconds: Math.round(sum(days.map((d) => d.aiFirstResponseSeconds)) / days.length),
      staffMinutes: Math.round(sum(days.map((d) => d.staffFirstResponseMinutes)) / days.length),
      slaMetShare: slaTotal ? slaMet / slaTotal : 1,
    },
  }
}
