// Test-only: a dashboard API response with a little activity, built for any period.
import type { StaffDashboard } from '../lib/staffApi'

const REASONS = ['Expired or expiring', 'Unreadable', 'Not a passport', 'Name mismatch', "Details don't match", 'Number missing']

export function sampleDashboard(days: 7 | 30 = 7, to = '2026-12-05'): StaffDashboard {
  const end = new Date(`${to}T00:00:00Z`)
  const dates = Array.from({ length: days }, (_, i) => {
    const day = new Date(end)
    day.setUTCDate(end.getUTCDate() - (days - 1 - i))
    return day.toISOString().slice(0, 10)
  })
  const zero = Object.fromEntries(REASONS.map((r) => [r, 0]))
  return {
    days,
    from: dates[0],
    to,
    daily: dates.map((date, i) => ({ date, chat: i === days - 1 ? 4 : 0, resolvedByAi: i === days - 1 ? 3 : 0, escalated: i === days - 1 ? 1 : 0 })),
    totals: { requests: 4, resolvedByAi: 3, escalated: 1 },
    channels: { chat: { connected: true, requests: 4 }, phone: { connected: false, requests: null }, email: { connected: false, requests: null } },
    categories: [{ name: 'Complaints', count: 1 }],
    topics: [
      { name: 'Application status', count: 2 },
      { name: 'General questions', count: 1 },
      { name: 'Complaint', count: 1 },
    ],
    rejections: {
      reasons: REASONS,
      daily: dates.map((date, i) => ({ date, counts: i === days - 1 ? { ...zero, 'Expired or expiring': 2, 'Name mismatch': 1 } : zero })),
    },
    firstReplyMs: 1250,
  }
}

export function emptyDashboard(days: 7 | 30 = 7): StaffDashboard {
  const sample = sampleDashboard(days)
  return {
    ...sample,
    daily: sample.daily.map((d) => ({ ...d, chat: 0, resolvedByAi: 0, escalated: 0 })),
    totals: { requests: 0, resolvedByAi: 0, escalated: 0 },
    channels: { ...sample.channels, chat: { connected: true, requests: 0 } },
    categories: [],
    topics: [],
    rejections: { ...sample.rejections, daily: sample.rejections.daily.map((d) => ({ ...d, counts: Object.fromEntries(REASONS.map((r) => [r, 0])) })) },
    firstReplyMs: null,
  }
}
