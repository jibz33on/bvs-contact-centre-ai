// Turns the staff dashboard API response into what the dashboard shows.
// Pure: the server counts real records; this only labels days and groups weeks.
import type { NamedCount, StaffDashboard } from './staffApi'

export type Period = 7 | 30

export interface DashboardMetrics {
  period: Period
  totals: { requests: number; chat: number }
  resolvedByAi: number
  escalated: number
  /** Only chat is connected; calls and email are future channels. */
  channels: { phone: boolean; email: boolean }
  requestsByDay: { labels: string[]; chat: number[] }
  categories: NamedCount[]
  commonIssues: NamedCount[]
  rejections: { labels: string[]; reasons: string[]; series: Record<string, number[]> }
  firstReplySeconds: number | null
}

const DAYS_PER_WEEK = 7
const sum = (xs: readonly number[]) => xs.reduce((a, b) => a + b, 0)

function dayLabel(iso: string, isToday: boolean, period: Period): string {
  if (isToday) return 'Today'
  const date = new Date(`${iso}T00:00:00Z`)
  return period === 7
    ? date.toLocaleDateString('en-GB', { weekday: 'short', timeZone: 'UTC' })
    : date.toLocaleDateString('en-GB', { day: 'numeric', month: 'short', timeZone: 'UTC' })
}

/** Per day for a week. For a month, weeks counted back from today; the oldest may be short. */
function rejectionBuckets(api: StaffDashboard, period: Period): DashboardMetrics['rejections'] {
  const days = api.rejections.daily
  const groups: (typeof days)[] = []
  if (period === 7) days.forEach((d) => groups.push([d]))
  else for (let end = days.length; end > 0; end -= DAYS_PER_WEEK) groups.unshift(days.slice(Math.max(0, end - DAYS_PER_WEEK), end))
  const labels = groups.map((g, i) => {
    const isLast = i === groups.length - 1
    if (period === 7) return dayLabel(g[0].date, isLast, period)
    return isLast ? 'This week' : `Week of ${dayLabel(g[0].date, false, 30)}`
  })
  const reasons = api.rejections.reasons
  const series = Object.fromEntries(reasons.map((r) => [r, groups.map((g) => sum(g.map((d) => d.counts[r] ?? 0)))]))
  return { labels, reasons, series }
}

export function dashboardMetrics(api: StaffDashboard): DashboardMetrics {
  const period = api.days
  const chat = api.daily.map((d) => d.chat)
  return {
    period,
    totals: { requests: api.totals.requests, chat: sum(chat) },
    resolvedByAi: api.totals.resolvedByAi,
    escalated: api.totals.escalated,
    channels: { phone: api.channels.phone.connected, email: api.channels.email.connected },
    requestsByDay: { labels: api.daily.map((d, i) => dayLabel(d.date, i === api.daily.length - 1, period)), chat },
    categories: api.categories,
    commonIssues: api.topics,
    rejections: rejectionBuckets(api, period),
    firstReplySeconds: api.firstReplyMs === null ? null : Math.round(api.firstReplyMs / 100) / 10,
  }
}
