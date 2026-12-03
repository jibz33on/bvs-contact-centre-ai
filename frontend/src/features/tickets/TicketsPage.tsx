import { useSearchParams } from 'react-router'
import { useCase } from '../../store/caseContext'
import { filterTickets, TICKET_TABS, type TicketTab } from '../../store/selectors'
import { Icon } from '../../ui/Icon'
import { PageHeader } from '../../ui/PageHeader'
import { TicketTable } from './TicketTable'

const isTab = (value: string | null): value is TicketTab => TICKET_TABS.some((t) => t.id === value)

export function TicketsPage() {
  const { state } = useCase()
  const [params, setParams] = useSearchParams()
  const tabParam = params.get('tab')
  const tab: TicketTab = isTab(tabParam) ? tabParam : 'all'
  const query = params.get('q') ?? ''

  // Keep tab and search in the URL so a filtered view can be shared or reloaded.
  function update(next: { tab?: TicketTab; q?: string }) {
    const merged = { tab, q: query, ...next }
    const search = new URLSearchParams()
    if (merged.tab !== 'all') search.set('tab', merged.tab)
    if (merged.q) search.set('q', merged.q)
    setParams(search, { replace: true })
  }

  const tickets = filterTickets(state, tab, query)

  return (
    <>
      <PageHeader title="Tickets" subtitle="Every chat, call, email and upload that needed a ticket." />
      <div className="toolbar">
        <div className="tabs" role="tablist" aria-label="Filter tickets">
          {TICKET_TABS.map((t) => (
            <button
              key={t.id}
              type="button"
              role="tab"
              aria-selected={t.id === tab}
              className={t.id === tab ? 'on' : ''}
              onClick={() => update({ tab: t.id })}
            >
              {t.label} <span className="muted">{filterTickets(state, t.id).length}</span>
            </button>
          ))}
        </div>
        <label className="search">
          <Icon name="search" size={16} />
          <span className="sr-only">Search tickets</span>
          <input
            type="search"
            placeholder="Name, reference or ticket number"
            value={query}
            onChange={(e) => update({ q: e.target.value })}
          />
        </label>
      </div>
      <TicketTable tickets={tickets} />
    </>
  )
}
