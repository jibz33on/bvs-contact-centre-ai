import type { ChartConfiguration } from 'chart.js'
import { useMemo } from 'react'
import { REJECTION_REASONS } from '../../data/history'
import type { DashboardMetrics } from '../../lib/metrics'
import { Card } from '../../ui/Card'
import { ChartCanvas } from '../../ui/ChartCanvas'
import { GRID_COLOR, SERIES_COLORS } from '../../ui/chartColors'
import { DataTable } from '../../ui/DataTable'

export function RejectionsChart({ metrics }: { metrics: DashboardMetrics }) {
  const { labels, series } = metrics.rejections
  const rows = REJECTION_REASONS.map((reason) => ({ name: reason, values: series[reason] }))

  const config = useMemo<ChartConfiguration>(
    () => ({
      type: 'bar',
      data: {
        labels,
        datasets: REJECTION_REASONS.map((reason, i) => ({
          label: reason,
          data: series[reason],
          backgroundColor: SERIES_COLORS[i],
          borderColor: '#fff',
          borderWidth: { top: 2 },
          borderRadius: 4,
          borderSkipped: 'bottom',
          maxBarThickness: 28,
        })),
      },
      options: {
        maintainAspectRatio: false,
        interaction: { mode: 'index', intersect: false },
        plugins: { legend: { position: 'bottom', labels: { boxWidth: 10, boxHeight: 10 } } },
        scales: {
          x: { stacked: true, grid: { display: false }, ticks: { maxRotation: 0 } },
          y: { stacked: true, beginAtZero: true, grid: { color: GRID_COLOR }, ticks: { precision: 0 } },
        },
      },
    }),
    [labels, series],
  )

  const unit = metrics.period === 7 ? 'per day' : 'per week'
  return (
    <Card title="Document rejections" action={<span className="small muted">By reason, {unit} · last {metrics.period} days</span>}>
      <ChartCanvas config={config} label={`Rejected or flagged documents ${unit}, split by reason: expired, unreadable, name mismatch, number check failed`} />
      <DataTable labels={labels} series={rows} />
    </Card>
  )
}
