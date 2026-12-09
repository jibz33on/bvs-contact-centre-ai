import { useEffect, useRef } from 'react'
import { Outlet, useLocation } from 'react-router'
import { pageKey } from './pageKey'
import { TopBar } from './TopBar'
import { UploadNotice } from './UploadNotice'

export function Shell() {
  const page = pageKey(useLocation().pathname)
  const isFirstPage = useRef(true)

  // A new page opens at the top, and keyboard and screen reader users start at its content.
  useEffect(() => {
    window.scrollTo(0, 0)
    if (isFirstPage.current) {
      isFirstPage.current = false
      return
    }
    document.getElementById('main')?.focus({ preventScroll: true })
  }, [page])

  return (
    <>
      <a className="skip-link" href="#main">
        Skip to content
      </a>
      <TopBar />
      <UploadNotice />
      <Outlet />
      <footer className="disclaimer">
        Demo for an assessment. All customers, documents and numbers are made up.
      </footer>
    </>
  )
}
