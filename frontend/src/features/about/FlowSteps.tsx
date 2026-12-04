import type { FlowStep } from './content'

/** A numbered left-to-right flow, wrapping on narrow screens. */
export function FlowSteps({ steps, label }: { steps: readonly FlowStep[]; label: string }) {
  return (
    <ol className="flow" aria-label={label}>
      {steps.map((step, i) => (
        <li key={step.title}>
          <span className="flow-number">{i + 1}</span>
          <b>{step.title}</b>
          <p className="small muted">{step.text}</p>
        </li>
      ))}
    </ol>
  )
}
