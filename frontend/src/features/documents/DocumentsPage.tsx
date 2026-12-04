import { useEffect, useMemo, useRef } from 'react'
import { useParams } from 'react-router'
import { useCase } from '../../store/caseContext'
import { documentGroups } from '../../store/documentSelectors'
import { useToday } from '../../store/useToday'
import { PageHeader } from '../../ui/PageHeader'
import { DocumentDetail } from './DocumentDetail'
import { GroupList } from './GroupList'
import { SetCard } from './SetCard'

/** Matches the breakpoint in documents.css where the list and the set stack. */
const SINGLE_COLUMN = '(max-width: 900px)'

export function DocumentsPage() {
  const { docId } = useParams()
  const { state } = useCase()
  const today = useToday()
  const groups = useMemo(() => documentGroups(state, today), [state, today])

  const group = groups.find((g) => g.docs.some((d) => d.doc.id === docId)) ?? groups[0]
  const item = group?.docs.find((d) => d.doc.id === docId) ?? group?.latest[0]
  const detail = useRef<HTMLDivElement>(null)

  // On a phone the set sits below the list, so bring it into view when one is picked.
  // Waits a frame so it runs after the shell's scroll-to-top on navigation.
  useEffect(() => {
    if (!docId || !window.matchMedia(SINGLE_COLUMN).matches) return
    const frame = requestAnimationFrame(() => detail.current?.scrollIntoView({ block: 'start' }))
    return () => cancelAnimationFrame(frame)
  }, [docId])

  const toReview = groups.filter((g) => g.summary.status === 'needs-review').length

  return (
    <>
      <PageHeader
        title="Documents"
        subtitle={`Passports, visa copies and Emirates IDs, grouped by customer. ${toReview} ${toReview === 1 ? 'set needs' : 'sets need'} a person.`}
      />
      {!group || !item ? (
        <p className="empty">No documents yet.</p>
      ) : (
        <div className="documents">
          <GroupList groups={groups} selectedKey={group.key} />
          <div className="stack" ref={detail}>
            <SetCard group={group} selectedId={item.doc.id} />
            <DocumentDetail key={item.doc.id} item={item} />
          </div>
        </div>
      )}
    </>
  )
}
