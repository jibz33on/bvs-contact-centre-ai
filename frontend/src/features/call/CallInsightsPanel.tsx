import type { CallInsights } from '../../lib/call'

const ROWS: ReadonlyArray<{ label: string; value: (i: CallInsights) => string | undefined }> = [
  { label: 'Caller', value: (i) => i.caller },
  { label: 'Reference', value: (i) => i.ref },
  { label: 'Intent', value: (i) => i.intent && `${i.intent} · ${Math.round((i.confidence ?? 0) * 100)}%` },
  { label: 'Travel date', value: (i) => i.travel },
  { label: 'Sentiment', value: (i) => i.sentiment },
  { label: 'Priority', value: (i) => i.priority },
]

/** What the AI has understood so far, filled in as the caller speaks. */
export function CallInsightsPanel({ insights }: { insights: CallInsights }) {
  return (
    <aside className="call-insights" aria-label="What the AI understood">
      <b className="small">AI is listening</b>
      <dl>
        {ROWS.map((row) => {
          const value = row.value(insights)
          return (
            <div key={row.label} className={value ? 'is-known' : undefined}>
              <dt>{row.label}</dt>
              <dd>{value ?? '—'}</dd>
            </div>
          )
        })}
      </dl>
    </aside>
  )
}
