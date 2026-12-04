import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import { BrowserRouter } from 'react-router'
import { App } from './app/App'
import { CaseProvider } from './store/CaseProvider'
import './styles/base.css'
import './styles/layout.css'
import './styles/components.css'
import './styles/chat.css'
import './styles/call.css'
import './styles/documents.css'
import './styles/about.css'

const root = document.getElementById('root')
if (!root) throw new Error('Missing #root element in index.html')

createRoot(root).render(
  <StrictMode>
    <BrowserRouter>
      <CaseProvider>
        <App />
      </CaseProvider>
    </BrowserRouter>
  </StrictMode>,
)
