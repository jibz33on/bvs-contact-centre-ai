import { Navigate, Route, Routes } from 'react-router'
import { HowItWorksPage } from '../features/about/HowItWorksPage'
import { DashboardPage } from '../features/dashboard/DashboardPage'
import { DocumentsPage } from '../features/documents/DocumentsPage'
import { PortalPage } from '../features/portal/PortalPage'
import { TicketPage } from '../features/tickets/TicketPage'
import { TicketsPage } from '../features/tickets/TicketsPage'
import { NotFoundPage } from './NotFoundPage'
import { Shell } from './Shell'
import { StaffLayout } from './StaffLayout'

export function App() {
  return (
    <Routes>
      <Route element={<Shell />}>
        <Route index element={<PortalPage />} />
        <Route path="staff" element={<StaffLayout />}>
          <Route index element={<Navigate to="dashboard" replace />} />
          <Route path="dashboard" element={<DashboardPage />} />
          <Route path="tickets" element={<TicketsPage />} />
          <Route path="tickets/:id" element={<TicketPage />} />
          <Route path="documents" element={<DocumentsPage />} />
          <Route path="documents/:docId" element={<DocumentsPage />} />
          <Route path="how-it-works" element={<HowItWorksPage />} />
          <Route path="*" element={<NotFoundPage />} />
        </Route>
        <Route path="*" element={<NotFoundPage />} />
      </Route>
    </Routes>
  )
}
