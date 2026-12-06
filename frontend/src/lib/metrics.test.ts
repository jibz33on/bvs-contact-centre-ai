import { describe, expect, it } from 'vitest'
import { sampleHistory } from '../testing/sampleHistory'
import { dashboardMetrics, NO_LIVE_ACTIVITY, rejectionReasonFor, type LiveActivity } from './metrics'

const TODAY = new Date('2026-12-04')
const history = sampleHistory(TODAY)
const sum = (xs: number[]) => xs.reduce((a, b) => a + b, 0)

describe('dashboardMetrics', () => {
  it('covers exactly the chosen period, ending today', () => {
    const week = dashboardMetrics(history, NO_LIVE_ACTIVITY, 7)
    const month = dashboardMetrics(history, NO_LIVE_ACTIVITY, 30)

    expect(week.requestsByDay.labels).toHaveLength(7)
    expect(month.requestsByDay.labels).toHaveLength(30)
    expect(week.requestsByDay.labels.at(-1)).toBe('Today')
  })

  it('adds up: channels make the total, and AI-resolved plus escalated make the total', () => {
    const m = dashboardMetrics(history, NO_LIVE_ACTIVITY, 7)

    expect(m.totals.chat + m.totals.phone + m.totals.email).toBe(m.totals.requests)
    expect(m.resolvedByAi + m.escalated).toBe(m.totals.requests)
    expect(sum(m.categories.map((c) => c.count))).toBe(m.totals.requests)
  })

  it('lists categories largest first', () => {
    const counts = dashboardMetrics(history, NO_LIVE_ACTIVITY, 7).categories.map((c) => c.count)

    expect(counts).toEqual([...counts].sort((a, b) => b - a))
  })

  it('shows rejections per day for a week and per full week for a month', () => {
    expect(dashboardMetrics(history, NO_LIVE_ACTIVITY, 7).rejections.labels).toHaveLength(7)
    expect(dashboardMetrics(history, NO_LIVE_ACTIVITY, 30).rejections.labels).toHaveLength(4)
  })

  it('adds what happened in this demo session to today', () => {
    const live: LiveActivity = {
      ...NO_LIVE_ACTIVITY,
      chat: 1,
      phone: 1,
      escalated: 2,
      categories: { Complaints: 1, 'Visa status': 1 },
      rejections: { Expired: 1 },
    }
    const before = dashboardMetrics(history, NO_LIVE_ACTIVITY, 7)
    const after = dashboardMetrics(history, live, 7)

    expect(after.totals.requests - before.totals.requests).toBe(2)
    expect(after.escalated - before.escalated).toBe(2)
    expect(after.requestsByDay.chat.at(-1)! - before.requestsByDay.chat.at(-1)!).toBe(1)
    expect(after.rejections.series.Expired.at(-1)! - before.rejections.series.Expired.at(-1)!).toBe(1)
  })

  it('reports response times and the share of SLAs met', () => {
    const { response } = dashboardMetrics(history, NO_LIVE_ACTIVITY, 7)

    expect(response.aiSeconds).toBeGreaterThan(0)
    expect(response.aiSeconds).toBeLessThan(15)
    expect(response.staffMinutes).toBeGreaterThan(60)
    expect(response.slaMetShare).toBeCloseTo(0.9, 1)
  })
})

describe('common issues', () => {
  it('lists the top customer questions, largest first, each within its category', () => {
    const m = dashboardMetrics(history, NO_LIVE_ACTIVITY, 7)
    const counts = m.commonIssues.map((i) => i.count)

    expect(m.commonIssues).toHaveLength(5)
    expect(counts).toEqual([...counts].sort((a, b) => b - a))
    for (const issue of m.commonIssues) {
      expect(issue.count).toBeLessThanOrEqual(m.categories.find((c) => c.name === issue.category)!.count)
    }
  })
})

describe('rejectionReasonFor', () => {
  it('groups check kinds into the reasons shown on the chart', () => {
    expect(rejectionReasonFor('expired')).toBe('Expired')
    expect(rejectionReasonFor('unreadable')).toBe('Unreadable')
    expect(rejectionReasonFor('name')).toBe('Name mismatch')
    expect(rejectionReasonFor('mrz')).toBe('Number check failed')
    expect(rejectionReasonFor('format')).toBe('Number check failed')
  })
})
