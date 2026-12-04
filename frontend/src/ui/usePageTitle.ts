import { useEffect } from 'react'

const APP_NAME = 'Contact Centre AI (Prototype)'

/** Names the browser tab after the page, so screen readers announce where you are. */
export function usePageTitle(title?: string): void {
  useEffect(() => {
    document.title = title ? `${title} · ${APP_NAME}` : APP_NAME
  }, [title])
}
