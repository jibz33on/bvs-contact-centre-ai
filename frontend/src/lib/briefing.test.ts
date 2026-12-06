import { describe, expect, it } from 'vitest'
import { emptyDashboard, sampleDashboard } from '../testing/sampleDashboard'
import { briefing } from './briefing'
import { dashboardMetrics } from './metrics'

const metrics = dashboardMetrics(sampleDashboard())
const text = (parts: ReturnType<typeof briefing>) => parts.map((p) => p.text).join('')

describe('briefing', () => {
  it('opens with volume and the share the AI handled alone', () => {
    expect(text(briefing({ metrics, highOpen: 0, overdue: 0, setsToReview: 0 }))).toMatch(
      /^4 requests in the last 7 days; 75% resolved by the AI without staff\./,
    )
  })

  it('links to urgent work when there is some', () => {
    const parts = briefing({ metrics, highOpen: 2, overdue: 1, setsToReview: 3 })
    expect(parts).toContainEqual({ text: '2 high-priority tickets need attention, 1 already overdue', to: '/staff/tickets?tab=high' })
    expect(parts).toContainEqual({ text: '3 uploads need a person', to: '/staff/documents' })
  })

  it('names the top rejection reason from real checks', () => {
    expect(text(briefing({ metrics, highOpen: 0, overdue: 0, setsToReview: 0 }))).toContain(
      'Expired or expiring is the top rejection reason (2 in the last 7 days).',
    )
  })
})

describe('briefing with no activity yet', () => {
  const empty = dashboardMetrics(emptyDashboard())

  it('says there are no requests instead of dividing by zero', () => {
    const said = text(briefing({ metrics: empty, highOpen: 0, overdue: 0, setsToReview: 0 }))
    expect(said).toContain('No requests in the last 7 days yet.')
    expect(said).not.toContain('NaN')
  })

  it('does not name a top rejection reason when nothing was rejected', () => {
    expect(text(briefing({ metrics: empty, highOpen: 0, overdue: 0, setsToReview: 0 }))).toContain('No documents have been rejected yet.')
  })
})

describe('briefing wording', () => {
  it('says "1 request", not "1 requests"', () => {
    const one = dashboardMetrics({ ...sampleDashboard(), totals: { requests: 1, resolvedByAi: 1, escalated: 0 } })
    expect(text(briefing({ metrics: one, highOpen: 0, overdue: 0, setsToReview: 0 }))).toMatch(/^1 request in the last 7 days;/)
  })
})
