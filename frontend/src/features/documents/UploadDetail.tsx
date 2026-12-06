import { Link } from 'react-router'
import type { StaffDocument } from '../../lib/staffApi'
import { Card } from '../../ui/Card'
import { Pill } from '../../ui/Pill'
import { receivedTime, STATUS_TONE } from './labels'

const BANNER_TONE = { ok: 'ok', bad: 'bad', warn: 'warn', neutral: 'accent', accent: 'accent' } as const

function Reading({ doc }: { doc: StaffDocument }) {
  if (!doc.read) return <p className="muted small">Nothing was read automatically.</p>
  const rows: Array<[string, string | null]> = [
    ['Name on the passport', doc.read.fullName],
    ['Name on the application', doc.customer],
    ['Passport number', doc.read.passportNumber],
    ['Nationality', doc.read.nationality],
    ['Expiry date', doc.read.expiryDate],
  ]
  return (
    <>
      <dl className="upload-facts">
        {rows.map(([label, value]) => (
          <div key={label}>
            <dt>{label}</dt>
            <dd>{value ?? '—'}</dd>
          </div>
        ))}
      </dl>
      <p className="muted small">
        Passport number masked, date of birth and photo hidden: the staff console has no login yet.
      </p>
    </>
  )
}

/** One upload: what the check found, what the AI suggests, and where to act (the ticket). */
export function UploadDetail({ doc, pairedWith }: { doc: StaffDocument; pairedWith?: StaffDocument }) {
  const tone = STATUS_TONE[doc.status]
  return (
    <Card title={`${doc.document} · ${doc.customer ?? 'Unknown customer'}`} action={<Pill tone={tone}>{doc.statusLabel}</Pill>}>
      <p className="muted small">
        {doc.ref ?? 'No reference'} · received {receivedTime(doc.receivedAt)} · {doc.files} {doc.files === 1 ? 'file' : 'files'}
        {pairedWith && (
          <>
            {' '}· checked together with <Link to={`/staff/documents/${pairedWith.id}`}>the other page</Link>
          </>
        )}
      </p>
      <div className={`outcome-banner tone-${BANNER_TONE[tone]}`}>
        <b>{doc.statusLabel}</b>
        <span>{doc.reason}</span>
      </div>
      <h3 className="upload-heading">Suggested next step (AI)</h3>
      <p>{doc.nextStep}</p>
      <p className="small">
        {doc.ticket ? (
          <>
            You decide. Act on <Link to={`/staff/tickets/${doc.ticket}`}>ticket #{doc.ticket}</Link>.
          </>
        ) : (
          <span className="muted">No ticket was needed for this upload.</span>
        )}
      </p>
      <h3 className="upload-heading">What Nova Pro read</h3>
      <Reading doc={doc} />
      {doc.checkedBy && <p className="muted small">Checked by {doc.checkedBy}; the rules decided the result.</p>}
    </Card>
  )
}
