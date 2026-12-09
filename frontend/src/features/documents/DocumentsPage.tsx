import { useEffect, useRef } from 'react'
import { useParams } from 'react-router'
import { useCase } from '../../store/caseContext'
import { useStaffDocuments } from '../../store/staffDocumentsContext'
import { PageHeader } from '../../ui/PageHeader'
import { UploadDetail } from './UploadDetail'
import { UploadList } from './UploadList'

/** Matches the breakpoint in documents.css where the list and the detail stack. */
const SINGLE_COLUMN = '(max-width: 900px)'

export function DocumentsPage() {
  const { docId } = useParams()
  const { data, error } = useStaffDocuments()
  const documents = data ?? []
  const doc = documents.find((d) => d.id === docId) ?? documents[0]
  const pairedWith = doc?.checkId ? documents.find((d) => d.checkId === doc.checkId && d.id !== doc.id) : undefined
  const detail = useRef<HTMLDivElement>(null)
  const { dispatch } = useCase()

  // Opening Documents means staff have seen the new uploads.
  useEffect(() => {
    dispatch({ type: 'documentsSeen' })
  }, [dispatch])

  // On a phone the detail sits below the list, so bring it into view when one is picked.
  useEffect(() => {
    if (!docId || !window.matchMedia(SINGLE_COLUMN).matches) return
    const frame = requestAnimationFrame(() => detail.current?.scrollIntoView({ block: 'start' }))
    return () => cancelAnimationFrame(frame)
  }, [docId])

  const toReview = documents.filter((d) => d.needsPerson).length
  const empty = data === undefined ? (error ? `${error}.` : 'Loading documents…') : 'No documents yet.'

  return (
    <>
      <PageHeader
        title="Documents"
        subtitle={`Every upload from the chat and what the check found. ${toReview} ${toReview === 1 ? 'needs' : 'need'} a person. Updates every 10 seconds.`}
      />
      {error && data && <p className="small text-bad">Couldn't refresh just now; showing the last list.</p>}
      {!doc ? (
        <p className="empty">{empty}</p>
      ) : (
        <div className="documents">
          <UploadList documents={documents} selectedId={doc.id} />
          <div className="stack" ref={detail}>
            <UploadDetail key={doc.id} doc={doc} pairedWith={pairedWith} />
          </div>
        </div>
      )}
    </>
  )
}
