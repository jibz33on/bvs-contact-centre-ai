import { Link } from 'react-router'
import { DOCUMENT_TYPES } from '../../lib/documentSets'
import type { DocumentGroup } from '../../store/documentSelectors'
import { Card } from '../../ui/Card'
import { Icon } from '../../ui/Icon'
import { Pill } from '../../ui/Pill'
import { documentState, SET_TONE, TYPE_ICON } from './labels'

/** The customer's whole set: one tile per type, cross-checks, and the next action. */
export function SetCard({ group, selectedId }: { group: DocumentGroup; selectedId: string }) {
  const olderCopies = group.docs.length - group.latest.length
  return (
    <Card
      title={`${group.customer} · document set`}
      action={
        group.ticketId ? (
          <Link to={`/staff/tickets/${group.ticketId}`} className="small">
            Open ticket #{group.ticketId} →
          </Link>
        ) : (
          <span className="small muted">Not linked to a ticket</span>
        )
      }
    >
      <div className={`set-banner tone-${SET_TONE[group.summary.status]}`}>
        <Pill tone={SET_TONE[group.summary.status]}>{group.summary.label}</Pill>
        <span>
          <b>Next:</b> {group.summary.nextAction}
        </span>
      </div>

      <div className="tiles">
        {DOCUMENT_TYPES.map((type) => {
          const item = group.latest.find((d) => d.scan.type === type)
          if (!item) {
            return (
              <div key={type} className="tile tile-missing">
                <Icon name={TYPE_ICON[type]} size={20} />
                <b>{type}</b>
                <span className="small">Not received</span>
              </div>
            )
          }
          const state = documentState(item)
          return (
            <Link key={type} to={`/staff/documents/${item.doc.id}`} className={`tile ${item.doc.id === selectedId ? 'on' : ''}`}>
              <Icon name={TYPE_ICON[type]} size={20} />
              <b>{type}</b>
              <Pill tone={state.tone}>{state.label}</Pill>
              <span className="small muted">
                {item.doc.source} · {item.doc.receivedAt}
              </span>
            </Link>
          )
        })}
      </div>
      {olderCopies > 0 && (
        <p className="small muted">
          {olderCopies} older {olderCopies === 1 ? 'copy is' : 'copies are'} kept on file; the set is judged on the newest of each type.
        </p>
      )}

      <h3 className="sub-head">Checked against each other</h3>
      <ul className="check-list">
        {group.cross.map((c) => (
          <li key={c.text} className={c.ok === null ? 'muted' : c.ok ? 'check-ok' : 'check-bad'}>
            <Icon name={c.ok === false ? 'cross' : c.ok ? 'check' : 'info'} size={16} />
            {c.text}
          </li>
        ))}
      </ul>
    </Card>
  )
}
