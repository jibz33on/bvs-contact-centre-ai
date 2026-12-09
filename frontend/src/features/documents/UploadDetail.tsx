import { Link } from 'react-router'
import type { FieldName, StaffDocument } from '../../lib/staffApi'
import { Card } from '../../ui/Card'
import { Pill } from '../../ui/Pill'
import { aiBadge, correctedNote, mrzBadge, mrzSays, mrzSummary, receivedTime, STATUS_TONE } from './labels'

const BANNER_TONE = { ok: 'ok', bad: 'bad', warn: 'warn', neutral: 'accent', accent: 'accent' } as const

function Images({ doc }: { doc: StaffDocument }) {
  return (
    <div className="upload-images">
      {doc.images.map((url, i) => (
        <a key={url} href={url} target="_blank" rel="noreferrer">
          {/* A PDF shows as a link; photos show inline. */}
          <img src={url} alt={`Uploaded page ${i + 1}`} loading="lazy" />
        </a>
      ))}
    </div>
  )
}

function Reading({ doc }: { doc: StaffDocument }) {
  if (!doc.read) return <p className="muted small">Nothing was read automatically.</p>
  const rows: Array<[string, string | null, FieldName]> = [
    ['Full name', doc.read.fullName, 'full_name'],
    ['Passport number', doc.read.passportNumber, 'passport_number'],
    ['Nationality', doc.read.nationality, 'nationality'],
    ['Date of birth', doc.read.dateOfBirth, 'date_of_birth'],
    ['Expiry date', doc.read.expiryDate, 'expiry_date'],
  ]
  const evidence = doc.evidence
  const mrzVisibility = evidence?.visibility?.mrz
  const codeSummary = mrzVisibility === 'covered'
    ? 'The passport code is covered.'
    : mrzVisibility === 'unreadable'
      ? 'The passport code is unreadable.'
      : evidence && mrzSummary(evidence.mrz)
  return (
    <>
      {codeSummary && <p className="small">{codeSummary}</p>}
      <dl className="upload-facts reading">
        {doc.customer && (
          <div>
            <dt>{doc.walkIn ? 'Name they typed in the chat' : 'Name on the application'}</dt>
            <dd>{doc.customer}</dd>
          </div>
        )}
        {rows.map(([label, value, field]) => {
          const visibility = evidence?.visibility?.[field]
          if (visibility) {
            return (
              <div key={field}>
                <dt>{label}</dt>
                <dd>{visibility === 'covered' ? 'Blank' : 'Unreadable'}</dd>
              </div>
            )
          }
          const ai = evidence ? aiBadge(evidence.confidence[field]) : null
          const isVerified = evidence?.verified ? Boolean(evidence.verified[field]) : evidence?.mrz !== 'unverified'
          const mrz = evidence
            ? mrzBadge(evidence.fields[field], isVerified, Boolean(evidence.check_failed?.[field]))
            : null
          const says = evidence ? mrzSays(evidence.fields[field], evidence.mrz_values?.[field], isVerified) : null
          const fixed = evidence ? correctedNote(evidence.corrected?.[field], value) : null
          return (
            <div key={field}>
              <dt>{label}</dt>
              <dd>{value ?? '—'}</dd>
              {says && <p className="mrz-says small">{says}</p>}
              {fixed && <p className="mrz-fixed small">{fixed}</p>}
              {value && (mrz || ai) && (
                <div className="badges">
                  {mrz && <Pill tone={mrz.tone}>{mrz.text}</Pill>}
                  {ai && <Pill tone={ai.tone}>{ai.text}</Pill>}
                </div>
              )}
            </div>
          )
        })}
      </dl>
      <p className="muted small">
        "Passport code" is the two lines of letters, numbers and &lt; at the bottom of the photo page. "Confirmed"
        means our rules proved the value with the code's built-in check digits. "AI confidence" is only the AI's own
        guess and is not checked.
      </p>
    </>
  )
}

/** One upload: the image, what the AI read from it, what it suggests, and where to act. */
export function UploadDetail({ doc, pairedWith }: { doc: StaffDocument; pairedWith?: StaffDocument }) {
  const tone = STATUS_TONE[doc.status]
  return (
    <Card title={`${doc.document} · ${doc.customer ?? 'Unknown customer'}`} action={<Pill tone={tone}>{doc.statusLabel}</Pill>}>
      <p className="demo-banner small">
        Demo only: there is no staff login, so everything here is visible to anyone. Upload sample or specimen
        passports only.
      </p>
      <p className="muted small">
        {doc.walkIn ? 'No application (checked against the name they typed)' : doc.ref} · received{' '}
        {receivedTime(doc.receivedAt)} · {doc.files} {doc.files === 1 ? 'file' : 'files'}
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
      <h3 className="upload-heading">The upload</h3>
      <Images doc={doc} />
      <h3 className="upload-heading">What the AI read</h3>
      <Reading doc={doc} />
    </Card>
  )
}
