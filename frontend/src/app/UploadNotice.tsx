import { useEffect } from 'react'
import { Link } from 'react-router'
import { useCase } from '../store/caseContext'

const SHOW_FOR_MS = 12_000

/** After a chat upload: tells the visitor staff can now review it, with a link straight to it. */
export function UploadNotice() {
  const { state, dispatch } = useCase()
  const id = state.uploadNotice

  useEffect(() => {
    if (!id) return
    const timer = window.setTimeout(() => dispatch({ type: 'uploadNoticeClosed' }), SHOW_FOR_MS)
    return () => window.clearTimeout(timer)
  }, [id, dispatch])

  if (!id) return null
  const close = () => dispatch({ type: 'uploadNoticeClosed' })
  return (
    <div className="upload-notice" role="status">
      <div>
        <b>Document uploaded</b>
        <span>Staff can now review it, with everything the AI read, in Staff console → Documents.</span>
      </div>
      <Link className="btn btn-primary" to={`/staff/documents/${id}`} onClick={close}>
        View in staff console
      </Link>
      <button type="button" className="upload-notice-close" onClick={close} aria-label="Close">
        ×
      </button>
    </div>
  )
}
