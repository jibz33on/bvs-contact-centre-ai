import { describe, expect, it } from 'vitest'
import { emptyDashboard, sampleDashboard } from '../testing/sampleDashboard'
import { dashboardMetrics } from './metrics'

describe('dashboardMetrics', () => {
  it('covers exactly the chosen period, ending today', () => {
    expect(dashboardMetrics(sampleDashboard(7)).requestsByDay.labels).toHaveLength(7)
    expect(dashboardMetrics(sampleDashboard(30)).requestsByDay.labels).toHaveLength(30)
    expect(dashboardMetrics(sampleDashboard(7)).requestsByDay.labels.at(-1)).toBe('Today')
  })

  it('keeps the server totals: AI-resolved plus escalated make the requests', () => {
    const m = dashboardMetrics(sampleDashboard())
    expect(m.resolvedByAi + m.escalated).toBe(m.totals.requests)
    expect(m.totals.chat).toBe(4)
  })

  it('marks calls and email as not connected', () => {
    expect(dashboardMetrics(sampleDashboard()).channels).toEqual({ phone: false, email: false })
  })

  it('shows rejections per day for a week and per week for a month, keeping every day', () => {
    const week = dashboardMetrics(sampleDashboard(7)).rejections
    const month = dashboardMetrics(sampleDashboard(30)).rejections
    expect(week.labels).toHaveLength(7)
    expect(month.labels).toEqual(expect.arrayContaining(['This week']))
    expect(month.labels).toHaveLength(5)
    expect(month.series['Expired or expiring'].reduce((a, b) => a + b, 0)).toBe(2)
  })

  it('uses the real topics as the most common issues, with no estimates', () => {
    expect(dashboardMetrics(sampleDashboard()).commonIssues[0]).toEqual({ name: 'Application status', count: 2 })
  })

  it('reports the AI first reply in seconds, or nothing when not measured', () => {
    expect(dashboardMetrics(sampleDashboard()).firstReplySeconds).toBe(1.3)
    expect(dashboardMetrics(emptyDashboard()).firstReplySeconds).toBeNull()
  })
})
