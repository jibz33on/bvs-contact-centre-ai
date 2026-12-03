import { useEffect } from 'react'
import { Outlet, useLocation } from 'react-router'
import { TopBar } from './TopBar'

export function Shell() {
  const { pathname } = useLocation()

  // A new page should open at the top, not where the last one was scrolled.
  useEffect(() => {
    window.scrollTo(0, 0)
  }, [pathname])

  return (
    <>
      <TopBar />
      <Outlet />
      <footer className="disclaimer">
        Prototype for an assessment. Not an official service of any organisation. All customers, documents and
        numbers are synthetic.
      </footer>
    </>
  )
}
