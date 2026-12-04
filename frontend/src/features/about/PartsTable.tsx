import { Pill, type Tone } from '../../ui/Pill'
import { PARTS, STAGE_LABEL, type Stage } from './content'

const STAGE_TONE: Record<Stage, Tone> = { demo: 'ok', aws: 'accent', planned: 'neutral' }

/** Each part of the system: what runs today, and what production adds. */
export function PartsTable() {
  return (
    <div className="table-wrap">
      <table className="table parts-table">
        <thead>
          <tr>
            <th scope="col">Part</th>
            <th scope="col">Today</th>
            <th scope="col">In production</th>
            <th scope="col">Status</th>
          </tr>
        </thead>
        <tbody>
          {PARTS.map((part) => (
            <tr key={part.name}>
              <th scope="row">{part.name}</th>
              <td>{part.today}</td>
              <td>{part.production}</td>
              <td>
                <Pill tone={STAGE_TONE[part.stage]}>{STAGE_LABEL[part.stage]}</Pill>
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}
