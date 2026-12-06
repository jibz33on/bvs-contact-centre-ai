import { useCallback, useMemo } from 'react'
import { useSearchParams } from 'react-router'
import { briefing } from '../../lib/briefing'
import { dashboardMetrics, type Period } from '../../lib/metrics'
import { loadStaffDashboard } from '../../lib/staffApi'
import { useCase } from '../../store/caseContext'
import { isEscalated, isOverdue, needsAction } from '../../store/selectors'
import { useStaffDocuments } from '../../store/staffDocumentsContext'
import { usePolling } from '../../store/usePolling'
import { useNow } from '../../store/useToday'
import { Card } from '../../ui/Card'
import { PageHeader } from '../../ui/PageHeader'
import { BarList } from './BarList'
import { Briefing } from './Briefing'
import { KpiRow } from './KpiRow'
import { LiveActivity } from './LiveActivity'
import { RejectionsChart } from './RejectionsChart'
import { RequestsChart } from './RequestsChart'

const PERIODS: readonly Period[] = [7, 30]

function Empty({ text }: { text: string }) {
  return <p className="muted small">{text}</p>
}

export function DashboardPage() {
  const { state } = useCase()
  const now = useNow()
  const [params, setParams] = useSearchParams()
  const period: Period = params.get('period') === '30' ? 30 : 7
  const load = useCallback(() => loadStaffDashboard(period), [period])
  const { data, error } = usePolling(load)
  const { data: documents } = useStaffDocuments()

  const metrics = useMemo(() => (data && data.days === period ? dashboardMetrics(data) : undefined), [data, period])
  const overdue = state.tickets.filter((t) => isOverdue(t, now)).length
  const escalated = state.tickets.filter(isEscalated).length

  const header = (
    <PageHeader
      title="Dashboard"
      subtitle="Real chats, tickets and passport checks from the database. Updates every 10 seconds."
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
  )
  if (!metrics) {
    return (
      <>
        {header}
        <p className="empty">{error ? `${error}.` : 'Loading the numbers…'}</p>
      </>
    )
  }

  const parts = briefing({
    metrics,
    highOpen: state.tickets.filter((t) => needsAction(t) && t.priority === 'High').length,
    overdue,
    setsToReview: documents?.filter((d) => d.needsPerson).length ?? 0,
  })

  return (
    <>
      {header}
      {error && <p className="small text-bad">Couldn't refresh just now; showing the last numbers.</p>}
      <Briefing parts={parts} />
      <KpiRow metrics={metrics} overdue={overdue} escalated={escalated} />
      <div className="dash-grid">
        <RequestsChart metrics={metrics} />
        <Card title="Ticket categories" action={<span className="small muted">Last {period} days · click one for its tickets</span>}>
          {metrics.categories.length ? (
            <BarList
              items={metrics.categories.map((c) => ({ label: c.name, count: c.count, to: `/staff/tickets?cat=${encodeURIComponent(c.name)}` }))}
            />
          ) : (
            <Empty text="No tickets yet." />
          )}
        </Card>
      </div>
      <div className="dash-grid dash-grid-3">
        <Card title="Most common issues" action={<span className="small muted">What chats asked · last {period} days</span>}>
          {metrics.commonIssues.length ? (
            <BarList items={metrics.commonIssues.map((i) => ({ label: i.name, count: i.count }))} />
          ) : (
            <Empty text="No requests yet." />
          )}
        </Card>
        <RejectionsChart metrics={metrics} />
        <LiveActivity events={state.events} />
      </div>
    </>
  )
}
