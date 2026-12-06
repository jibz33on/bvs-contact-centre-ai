import { Link } from 'react-router'
import type { DashboardMetrics } from '../../lib/metrics'

const fmt = (n: number) => n.toLocaleString('en-GB')

function hoursAndMinutes(minutes: number): string {
  const h = Math.floor(minutes / 60)
  const m = minutes % 60
  return h ? `${h} h ${m} m` : `${m} m`
}

interface KpiRowProps {
  metrics: DashboardMetrics
  overdue: number
  /** Open tickets the overdue rule raised or sent to the supervisor. */
  escalated: number
}

export function KpiRow({ metrics, overdue, escalated }: KpiRowProps) {
  const { totals, response } = metrics
  const aiShare = totals.requests ? Math.round((metrics.resolvedByAi / totals.requests) * 100) : 0
  return (
    <div className="kpis" role="group" aria-label={`Totals for the last ${metrics.period} days`}>
      <div className="kpi">
        <span className="muted">Requests · last {metrics.period} days</span>
        <b>{fmt(totals.requests)}</b>
        <span className="small muted">
          {fmt(totals.chat)} chat · {fmt(totals.phone)} calls · {fmt(totals.email)} email
        </span>
      </div>
      <div className="kpi">
        <span className="muted">Resolved by AI</span>
        <b>{aiShare}%</b>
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
        <span className="muted">Average first response</span>
        {response.aiSeconds ? (
          <>
            <b>{response.aiSeconds} sec</b>
            <span className="small muted">
              AI · staff {hoursAndMinutes(response.staffMinutes)} · {Math.round(response.slaMetShare * 100)}% within SLA
            </span>
          </>
        ) : (
          <>
            <b>—</b>
            <span className="small muted">Not measured yet</span>
          </>
        )}
      </div>
    </div>
  )
}
