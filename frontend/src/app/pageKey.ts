// Which navigations count as opening a new page (scroll to top, move focus).
// Picking another document keeps you on the documents page, so it does not.

const SAME_PAGE_PREFIXES = ['/staff/documents']

export function pageKey(pathname: string): string {
  const path = pathname.length > 1 ? pathname.replace(/\/+$/, '') : pathname
  return SAME_PAGE_PREFIXES.find((prefix) => path === prefix || path.startsWith(`${prefix}/`)) ?? path
}
