import type { ChartConfiguration } from 'chart.js'
import { useMemo } from 'react'
import type { DashboardMetrics } from '../../lib/metrics'
import { Card } from '../../ui/Card'
import { ChartCanvas } from '../../ui/ChartCanvas'
import { GRID_COLOR, SERIES_COLORS } from '../../ui/chartColors'
import { DataTable } from '../../ui/DataTable'

export function RequestsChart({ metrics }: { metrics: DashboardMetrics }) {
  const { labels, chat } = metrics.requestsByDay
  const series = useMemo(() => [{ name: 'Chat', values: chat }], [chat])

  const config = useMemo<ChartConfiguration>(
    () => ({
      type: 'line',
      data: {
        labels,
        datasets: series.map((s, i) => ({
          label: s.name,
          data: s.values,
          borderColor: SERIES_COLORS[i],
          backgroundColor: SERIES_COLORS[i],
          borderWidth: 2,
          tension: 0.3,
          pointRadius: 0,
          pointHoverRadius: 4,
        })),
      },
      options: {
        maintainAspectRatio: false,
        interaction: { mode: 'index', intersect: false },
        plugins: { legend: { position: 'bottom', labels: { boxWidth: 10, boxHeight: 10 } } },
        scales: {
          x: { grid: { display: false }, ticks: { maxRotation: 0, autoSkipPadding: 12 } },
          y: { beginAtZero: true, grid: { color: GRID_COLOR } },
        },
      },
    }),
    [labels, series],
  )

  return (
    <Card title="Requests per day" action={<span className="small muted">Chat · last {metrics.period} days</span>}>
      <ChartCanvas config={config} label={`Chat requests per day over the last ${metrics.period} days`} />
      <p className="small muted">Calls and email: not connected yet (the phone call on this site is a simulation).</p>
      <DataTable labels={labels} series={series} />
    </Card>
  )
}
