import { useMemo } from 'react'
import { useSearchParams } from 'react-router'
import { buildHistory } from '../../data/history'
import { briefing } from '../../lib/briefing'
import { dashboardMetrics, type Period } from '../../lib/metrics'
import { useCase } from '../../store/caseContext'
import { liveActivity } from '../../store/dashboardSelectors'
import { documentsNeedingReview } from '../../store/documentSelectors'
import { isEscalated, isOverdue, needsAction } from '../../store/selectors'
import { useNow, useToday } from '../../store/useToday'
import { Card } from '../../ui/Card'
import { PageHeader } from '../../ui/PageHeader'
import { BarList } from './BarList'
import { Briefing } from './Briefing'
import { KpiRow } from './KpiRow'
import { LiveActivity } from './LiveActivity'
import { RejectionsChart } from './RejectionsChart'
import { RequestsChart } from './RequestsChart'

const PERIODS: readonly Period[] = [7, 30]

export function DashboardPage() {
  const { state } = useCase()
  const today = useToday()
  const now = useNow()
  const [params, setParams] = useSearchParams()
  const period: Period = params.get('period') === '30' ? 30 : 7

  const history = useMemo(() => buildHistory(today), [today])
  const metrics = useMemo(() => dashboardMetrics(history, liveActivity(state, today), period), [history, state, today, period])
  const overdue = state.tickets.filter((t) => isOverdue(t, now)).length
  const escalated = state.tickets.filter(isEscalated).length
  const parts = briefing({
    metrics,
    highOpen: state.tickets.filter((t) => needsAction(t) && t.priority === 'High').length,
    overdue,
    setsToReview: documentsNeedingReview(state, today),
  })

  return (
    <>
      <PageHeader
        title="Dashboard"
        subtitle="Sample history plus everything that happens in this demo, live."
        actions={
          <div className="segmented" role="group" aria-label="Period">
            {PERIODS.map((p) => (
              <button key={p} type="button" aria-pressed={p === period} onClick={() => setParams(p === 7 ? {} : { period: String(p) }, { replace: true })}>
                {p} days
              </button>
            ))}
          </div>
        }
      />
      <Briefing parts={parts} />
      <KpiRow metrics={metrics} overdue={overdue} escalated={escalated} />
      <div className="dash-grid">
        <RequestsChart metrics={metrics} />
        <Card title="Categories" action={<span className="small muted">Last {period} days · click one for its tickets</span>}>
          <BarList
            items={metrics.categories.map((c) => ({ label: c.name, count: c.count, to: `/staff/tickets?cat=${encodeURIComponent(c.name)}` }))}
          />
        </Card>
      </div>
      <div className="dash-grid dash-grid-3">
        <Card title="Most common issues" action={<span className="small muted">Last {period} days</span>}>
          <BarList items={metrics.commonIssues.map((i) => ({ label: i.text, count: i.count }))} />
        </Card>
        <RejectionsChart metrics={metrics} />
        <LiveActivity events={state.events} />
      </div>
    </>
  )
}
