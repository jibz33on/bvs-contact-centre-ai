// The short "AI briefing" at the top of the dashboard: the few facts a team
// lead needs first, each linking to where they can act. Template-based for now;
// the backend can ask Bedrock to write it from the same inputs.
import { REJECTION_REASONS } from '../data/history'
import type { DashboardMetrics } from './metrics'

export interface BriefingPart {
  text: string
  to?: string
}

export interface BriefingInput {
  metrics: DashboardMetrics
  highOpen: number
  overdue: number
  setsToReview: number
}

const plural = (n: number, one: string, many: string) => `${n} ${n === 1 ? one : many}`

function documentTrend(metrics: DashboardMetrics): string {
  const { series } = metrics.rejections
  const perBucket = series.Expired.map((_, i) => REJECTION_REASONS.reduce((total, r) => total + series[r][i], 0))
  if (sumOf(perBucket) === 0) return 'No documents have been rejected yet.'
  const top = [...REJECTION_REASONS].sort((a, b) => sumOf(series[b]) - sumOf(series[a]))[0]
  const first = perBucket[0]
  const last = perBucket[perBucket.length - 1]
  const change = first ? Math.round(((first - last) / first) * 100) : 0
  const trend = change > 0 ? `rejections are down ${change}% since the start of the period` : 'rejections are steady'
  return `${top} documents are the top rejection reason; ${trend}.`
}

const sumOf = (xs: number[]) => xs.reduce((a, b) => a + b, 0)

export function briefing({ metrics, highOpen, overdue, setsToReview }: BriefingInput): BriefingPart[] {
  const { requests } = metrics.totals
  const share = requests ? Math.round((metrics.resolvedByAi / requests) * 100) : 0
  const opening = requests
    ? `${requests.toLocaleString('en-GB')} requests in the last ${metrics.period} days; ${share}% resolved by the AI without staff. `
    : `No requests in the last ${metrics.period} days yet. `
  const parts: BriefingPart[] = [{ text: opening }]

  if (highOpen > 0) {
    const late = overdue > 0 ? `, ${overdue} already overdue` : ''
    parts.push({ text: `${plural(highOpen, 'high-priority ticket needs', 'high-priority tickets need')} attention${late}`, to: '/staff/tickets?tab=high' })
    parts.push({ text: '. ' })
  } else {
    parts.push({ text: 'No high-priority tickets are waiting. ' })
  }

  if (setsToReview > 0) {
    parts.push({ text: `${plural(setsToReview, 'document set needs', 'document sets need')} review`, to: '/staff/documents' })
    parts.push({ text: '. ' })
  }

  parts.push({ text: documentTrend(metrics) })
  return parts
}
