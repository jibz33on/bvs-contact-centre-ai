import { describe, expect, it } from 'vitest'
import { buildHistory } from '../data/history'
import { briefing } from './briefing'
import { dashboardMetrics, NO_LIVE_ACTIVITY } from './metrics'

const metrics = dashboardMetrics(buildHistory(new Date('2026-12-04')), NO_LIVE_ACTIVITY, 7)
const text = (parts: ReturnType<typeof briefing>) => parts.map((p) => p.text).join('')

describe('briefing', () => {
  it('opens with volume and the share the AI handled alone', () => {
    const parts = briefing({ metrics, highOpen: 0, overdue: 0, setsToReview: 0 })

    expect(text(parts)).toMatch(/^[\d,]+ requests in the last 7 days; 68% resolved by the AI without staff\./)
  })

  it('links to urgent work when there is some', () => {
    const parts = briefing({ metrics, highOpen: 2, overdue: 1, setsToReview: 3 })

    expect(parts).toContainEqual({ text: '2 high-priority tickets need attention, 1 already overdue', to: '/staff/tickets?tab=high' })
    expect(parts).toContainEqual({ text: '3 document sets need review', to: '/staff/documents' })
  })

  it('says so when nothing urgent is waiting', () => {
    expect(text(briefing({ metrics, highOpen: 0, overdue: 0, setsToReview: 0 }))).toContain('No high-priority tickets are waiting.')
  })

  it('names the top document problem and how it is trending', () => {
    const month = dashboardMetrics(buildHistory(new Date('2026-12-04')), NO_LIVE_ACTIVITY, 30)

    expect(text(briefing({ metrics: month, highOpen: 0, overdue: 0, setsToReview: 0 }))).toMatch(
      /Expired documents are the top rejection reason; rejections are down \d+% since the start of the period\./,
    )
  })
})
