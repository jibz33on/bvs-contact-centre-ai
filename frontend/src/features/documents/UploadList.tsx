import { Link } from 'react-router'
import type { StaffDocument } from '../../lib/staffApi'
import { Pill } from '../../ui/Pill'
import { receivedTime, STATUS_TONE } from './labels'

/** Every upload, the ones needing a person first (the server sends them in that order). */
export function UploadList({ documents, selectedId }: { documents: StaffDocument[]; selectedId: string }) {
  return (
    <nav className="group-list" aria-label="Uploads">
      {documents.map((doc) => (
        <Link
          key={doc.id}
          to={`/staff/documents/${doc.id}`}
          className={`group-row ${doc.id === selectedId ? 'on' : ''}`}
          aria-current={doc.id === selectedId ? 'true' : undefined}
        >
          <span className="group-name">
            <b>{doc.customer ?? 'Unknown customer'}</b>
            <span className="muted small">
              {doc.document} · {doc.ref ?? 'No application'} · {receivedTime(doc.receivedAt)}
            </span>
          </span>
          <Pill tone={STATUS_TONE[doc.status]}>{doc.statusLabel}</Pill>
        </Link>
      ))}
    </nav>
  )
}
