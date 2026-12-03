import { fieldLabel } from '../../lib/documentChecks'
import { formatDate } from '../../lib/dates'
import type { AnalysedDocument } from '../../store/documentSelectors'
import type { FieldKey } from '../../store/types'
import { Card } from '../../ui/Card'
import { Icon } from '../../ui/Icon'
import { Pill } from '../../ui/Pill'
import { DecisionButtons } from './DecisionButtons'
import { documentState, OUTCOME_TONE } from './labels'
import { Specimen } from './Specimen'

const DATE_FIELDS: readonly FieldKey[] = ['dateOfBirth', 'expiry']
const LOW_CONFIDENCE = 0.6

export function DocumentDetail({ item }: { item: AnalysedDocument }) {
  const { scan, checks, outcome, doc } = item
  const fields = Object.entries(scan.fields) as Array<[FieldKey, { value: string | null; confidence: number }]>
  return (
    <>
      <div className={`outcome-banner tone-${OUTCOME_TONE[outcome.status]}`}>
        <b>
          {scan.type}: {outcome.label}
        </b>
        <span>{outcome.reason}</span>
        {outcome.fix && <span className="small">Suggested action: {outcome.fix}</span>}
      </div>
      <div className="doc-grid">
        <Card title="Uploaded image">
          <Specimen scan={scan} />
          <p className="small muted">
            {doc.fileName} · {doc.source} · {doc.receivedAt}. These checks show the data is complete and consistent;
            they do not prove a document is genuine.
          </p>
        </Card>
        <div className="stack">
          <Card title="Extracted fields" action={<Pill tone="accent">{scan.mrz ? 'MRZ + OCR' : 'OCR'}</Pill>}>
            <dl className="fields">
              <div className="field">
                <dt>Detected type</dt>
                <dd>
                  {scan.type} <span className="muted small">{Math.round(scan.typeConfidence * 100)}%</span>
                </dd>
              </div>
              {fields.map(([key, f]) => (
                <div key={key} className="field">
                  <dt>{fieldLabel(scan.type, key)}</dt>
                  <dd>
                    {f.value ? (DATE_FIELDS.includes(key) ? formatDate(f.value) : f.value) : <span className="text-bad">Not readable</span>}
                    <span className={`conf ${f.confidence < LOW_CONFIDENCE ? 'conf-low' : ''}`}>
                      <span style={{ width: `${Math.round(f.confidence * 100)}%` }} />
                    </span>
                    <span className="muted small">{Math.round(f.confidence * 100)}%</span>
                  </dd>
                </div>
              ))}
            </dl>
          </Card>
          <Card title="Automatic checks">
            <ul className="check-list">
              {checks.map((c) => (
                <li key={c.text} className={c.ok ? 'check-ok' : 'check-bad'}>
                  <Icon name={c.ok ? 'check' : 'cross'} size={16} />
                  {c.text}
                </li>
              ))}
            </ul>
            <div className="decision">
              <span className="small muted">Staff decision</span>
              {doc.decision ? <Pill tone={documentState(item).tone}>{documentState(item).label}</Pill> : <DecisionButtons item={item} />}
            </div>
          </Card>
        </div>
      </div>
    </>
  )
}
