import { Link } from 'react-router'
import type { DashboardMetrics } from '../../lib/metrics'

const fmt = (n: number) => n.toLocaleString('en-GB')

interface KpiRowProps {
  metrics: DashboardMetrics
  overdue: number
  /** Open tickets the overdue rule raised or sent to the supervisor. */
  escalated: number
}

export function KpiRow({ metrics, overdue, escalated }: KpiRowProps) {
  const { totals, firstReplySeconds } = metrics
  const aiShare = totals.requests ? Math.round((metrics.resolvedByAi / totals.requests) * 100) : 0
  return (
    <div className="kpis" role="group" aria-label={`Totals for the last ${metrics.period} days`}>
      <div className="kpi">
        <span className="muted">Requests · last {metrics.period} days</span>
        <b>{fmt(totals.requests)}</b>
        <span className="small muted">{fmt(totals.chat)} chat · calls and email not connected yet</span>
      </div>
      <div className="kpi">
        <span className="muted">Resolved by AI</span>
        <b>{totals.requests ? `${aiShare}%` : '—'}</b>
        <span className="small muted">{fmt(metrics.resolvedByAi)} with no staff needed</span>
      </div>
      <Link className="kpi" to="/staff/tickets?tab=overdue">
        <span className="muted">Escalated to staff</span>
        <b>{fmt(metrics.escalated)}</b>
        <span className={`small ${overdue || escalated ? 'text-bad' : 'muted'}`}>
          {overdue} overdue · {escalated} escalated right now →
        </span>
      </Link>
      <div className="kpi">
        <span className="muted">AI first reply</span>
        <b>{firstReplySeconds === null ? '—' : firstReplySeconds < 0.1 ? 'Under 0.1 sec' : `${firstReplySeconds} sec`}</b>
        <span className="small muted">
          {firstReplySeconds === null ? 'Not measured yet' : 'Average, from the first real question'}
        </span>
      </div>
    </div>
  )
}
