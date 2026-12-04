// A Chart.js chart as a React component. Only the pieces we use are
// registered, so the bundle stays small.
import {
  BarController,
  BarElement,
  CategoryScale,
  Chart,
  Filler,
  Legend,
  LinearScale,
  LineController,
  LineElement,
  PointElement,
  Tooltip,
  type ChartConfiguration,
} from 'chart.js'
import { useEffect, useRef } from 'react'

Chart.register(BarController, BarElement, CategoryScale, Filler, Legend, LinearScale, LineController, LineElement, PointElement, Tooltip)
Chart.defaults.font.family = 'Inter, system-ui, sans-serif'
Chart.defaults.color = '#6b7280'

interface ChartCanvasProps {
  config: ChartConfiguration
  /** One sentence describing what the chart shows, for screen readers. */
  label: string
  height?: number
}

export function ChartCanvas({ config, label, height = 240 }: ChartCanvasProps) {
  const canvas = useRef<HTMLCanvasElement>(null)

  useEffect(() => {
    if (!canvas.current) return
    const chart = new Chart(canvas.current, config)
    return () => chart.destroy()
  }, [config])

  return (
    <div style={{ height }}>
      <canvas ref={canvas} role="img" aria-label={label} />
    </div>
  )
}
