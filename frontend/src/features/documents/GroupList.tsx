import { Link } from 'react-router'
import { DOCUMENT_TYPES } from '../../lib/documentSets'
import type { DocumentGroup } from '../../store/documentSelectors'
import { Icon } from '../../ui/Icon'
import { Pill } from '../../ui/Pill'
import { documentState, SET_TONE, TYPE_ICON } from './labels'

/** One row per customer: which documents arrived, and the state of the whole set. */
export function GroupList({ groups, selectedKey }: { groups: DocumentGroup[]; selectedKey?: string }) {
  return (
    <nav className="group-list" aria-label="Customers with documents">
      {groups.map((g) => (
        <Link
          key={g.key}
          to={`/staff/documents/${g.latest[0].doc.id}`}
          className={`group-row ${g.key === selectedKey ? 'on' : ''}`}
          aria-current={g.key === selectedKey ? 'true' : undefined}
        >
          <span className="group-name">
            <b>{g.customer}</b>
            <span className="muted small">{g.ref ?? 'No reference'}</span>
          </span>
          <span className="type-dots">
            {DOCUMENT_TYPES.map((type) => {
              const item = g.latest.find((d) => d.scan.type === type)
              const state = item ? documentState(item) : undefined
              return (
                <span key={type} className={`type-dot tone-${state?.tone ?? 'missing'}`} title={`${type}: ${state?.label ?? 'not received'}`}>
                  <Icon name={TYPE_ICON[type]} size={16} />
                </span>
              )
            })}
          </span>
          <Pill tone={SET_TONE[g.summary.status]}>{g.summary.label}</Pill>
        </Link>
      ))}
    </nav>
  )
}
