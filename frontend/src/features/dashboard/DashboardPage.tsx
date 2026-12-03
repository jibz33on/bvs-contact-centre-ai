import { Link } from 'react-router'
import { useCase } from '../../store/caseContext'
import { isOverdue, needsAction } from '../../store/selectors'
import { Card } from '../../ui/Card'
import { ComingSoon } from '../../ui/ComingSoon'
import { PageHeader } from '../../ui/PageHeader'
import { LiveActivity } from './LiveActivity'

// Step 1: live counts from the shared store. Charts and trends arrive in step 4.
export function DashboardPage() {
  const { state } = useCase()
  const tickets = state.tickets
  const kpis = [
    { label: 'Tickets', value: tickets.length, to: 'all' },
    { label: 'Needs action', value: tickets.filter(needsAction).length, to: 'needs-action' },
    { label: 'Overdue', value: tickets.filter(isOverdue).length, to: 'overdue' },
    { label: 'Resolved by AI', value: tickets.filter((t) => t.status === 'Resolved by AI').length, to: 'resolved-by-ai' },
  ]

  return (
    <>
      <PageHeader title="Dashboard" subtitle="Today at a glance. Click a number to see those tickets." />
      <div className="kpis">
        {kpis.map((kpi) => (
          <Link key={kpi.label} className="kpi" to={`/staff/tickets?tab=${kpi.to}`}>
            <span className="muted">{kpi.label}</span>
            <b>{kpi.value}</b>
          </Link>
        ))}
      </div>
      <div className="two-col">
        <Card title="Trends">
          <ComingSoon icon="dashboard" text="Categories, common issues, document rejections and response times arrive in step 4." />
        </Card>
        <LiveActivity events={state.events} />
      </div>
    </>
  )
}
